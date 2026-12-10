"""Measure how accurately a model plans multi-step Workbench requests (run by hand, never in CI).

    uv run --all-extras python scripts/eval_nl_assistant.py --provider ollama [--model qwen2.5:7b] [--runs 3]
    uv run --all-extras python scripts/eval_nl_assistant.py --provider stub      # the offline grammar alone
    uv run --all-extras python scripts/eval_nl_assistant.py --provider ollama --grammar-first   # as the app routes

Each request in ``scripts/data/nl_assistant_eval_set.toml`` is planned ``--runs`` times on the Leavenworth fixture
through the same ``Assistant.plan`` the Workbench uses (tools, grounding, repairs), and nothing it plans is
dispatched (only the case's own ``select_first`` selection is). A plan is "correct" when its steps have the expected
Action types in order and every expected field matches; "valid" when the model's answer checked out at all (after
any repairs). It prints a per-request table, totals (correct, valid, repairs, keys left out,
splits, tokens) and the misses, then a breakdown by the case's complexity ``level`` (the chat-first scope's
routing levels). Cases marked ``pending`` wait for a capability the scope adds; they are scored and listed apart,
so the headline counts only what the Workbench is meant to do today.

``--provider stub`` plans every case with the offline grammar (no model, no tokens). ``--grammar-first`` lets the
grammar answer what it reads before the model is asked, as the app does; the ``grammar`` column counts those.

Options left out follow your netstead settings. It calls whichever provider you name: a remote provider spends real
tokens (runs x requests calls, plus repairs). With a local Ollama, grounding is on by default, as in the app.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
import time
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from netstead.fixtures import leavenworth
from netstead.select.parse import StubParser
from netstead.workbench import Session

EVAL_SET = Path(__file__).resolve().parent / "data" / "nl_assistant_eval_set.toml"
#: The chat-first scope's complexity levels, plus ``answer`` (reply only), in report order.
LEVELS = ("grammar", "intent", "plan", "code", "answer")
#: How close a number must be to the expected one (relative): 40.2335 matches an expected 40.23.
NUMBER_TOLERANCE = 0.005


def load_cases(path: Path) -> list[dict[str, Any]]:
    """The eval cases: ``utterance``, ``level``, ``expect`` (a list) and optional ``select_first`` / ``no_calls`` /
    ``pending``."""
    cases = tomllib.loads(path.read_text())["case"]
    for case in cases:
        case.setdefault("expect", [])
        case.setdefault("level", "intent")
        if case["level"] not in LEVELS:
            raise ValueError(f"{case['utterance']!r}: level {case['level']!r} is not one of {', '.join(LEVELS)}")
    return cases


def _norm(value: Any) -> Any:
    return re.sub(r"[\s\-_]+", "", value).casefold() if isinstance(value, str) else value


def _same(got: Any, want: Any) -> bool:
    """Whether ``got`` matches ``want``: strings without case, spaces, dashes or underscores; numbers within the tolerance."""
    if isinstance(got, bool) or isinstance(want, bool):
        return got is want
    if isinstance(got, int | float) and isinstance(want, int | float):
        return abs(got - want) <= NUMBER_TOLERANCE * max(abs(want), 1)
    return _norm(got) == _norm(want)


def _get(obj: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        if isinstance(obj, list) and part.isdigit() and int(part) < len(obj):
            obj = obj[int(part)]
        elif isinstance(obj, dict):
            obj = obj.get(part)
        else:
            return None
    return obj


def check(got: list[dict[str, Any]], expect: list[dict[str, Any]]) -> list[str]:
    """What is wrong with the planned steps ``got`` (Action dumps) against ``expect`` (empty when correct)."""
    if len(got) != len(expect):
        return [f"{len(got)} step(s), expected {len(expect)}"]
    errors = []
    for i, (step, want) in enumerate(zip(got, expect, strict=True), start=1):
        if step["type"] != want["type"]:
            errors.append(f"step {i}: {step['type']}, expected {want['type']}")
            continue
        for key, value in want.items():
            if key != "type" and not _same(_get(step, key), value):
                errors.append(f"step {i}: {key}={_get(step, key)!r}, expected {value!r}")
    return errors


@dataclass(frozen=True)
class Row:
    """One request's outcome over the runs: correct plans, valid plans, plans the grammar made, mean seconds."""

    utterance: str
    level: str
    pending: str | None
    correct: int
    valid: int
    grammar: int
    seconds: float
    tokens: int


@dataclass
class EvalResult:
    """One :class:`Row` per request, the misses, and the totals."""

    runs: int
    rows: list[Row] = field(default_factory=list)
    misses: list[tuple[str, str]] = field(default_factory=list)
    tokens: int = 0
    repairs: int = 0
    ignored: int = 0  # keys left out of read-only calls (Plan.ignored)
    split: int = 0  # read-only calls whose stray keys became a call of their own (Plan.split)
    dispatched: int = 0  # Actions the assistant dispatched: always 0 (planning only)


def run_eval(
    cases: list[dict[str, Any]],
    *,
    runs: int,
    overrides: Mapping[str, Any] | None = None,
    provider: Any = None,
    environ: Mapping[str, str] | None = None,
    project_dir: str | Path | None = None,
    grammar_first: bool = False,
) -> EvalResult:
    """Plan every case ``runs`` times on Leavenworth; ``provider`` (tests) replaces the one the settings name.

    Without ``grammar_first`` every case reaches the model (no offline-planner shortcut), so the model is what is
    scored; with it, the grammar answers what it reads first, as in the app.
    """
    source = str(leavenworth.parquet_dir())
    settings = {"io.allowed_roots": [source], "select.grammar_first": grammar_first, **(overrides or {})}
    out = EvalResult(runs)
    with tempfile.TemporaryDirectory() as tmp:
        session = Session(
            project_dir=project_dir or tmp,
            overrides=settings,
            parser=StubParser(),
            plugins=[],
            environ=environ,
            assistant_provider=provider,
        )
        session.dispatch({"type": "open_network", "source": source})
        if provider is None and session.settings.select.provider == "ollama":
            _probe_ollama(session)
        for case in cases:
            ok = valid = grammar = tokens = 0
            seconds = 0.0
            for _ in range(runs):
                if case.get("select_first"):
                    session.dispatch({"type": "select", "link_ids": case["select_first"]})
                else:
                    session.dispatch({"type": "clear_selection"})
                start = time.monotonic()
                try:
                    plan = session.assistant.plan(case["utterance"])
                except Exception as exc:  # boundary: a failed plan is a miss, reported below
                    out.misses.append((case["utterance"], f"{type(exc).__name__}: {exc}"))
                    continue
                finally:
                    seconds += time.monotonic() - start
                valid += 1
                grammar += plan.provider == "stub" and bool(plan.actions)
                tokens += plan.tokens
                out.tokens += plan.tokens
                out.repairs += plan.attempts - 1
                out.ignored += len(plan.ignored)
                out.split += len(plan.split)
                got = [a.model_dump(mode="json") for a in plan.actions]
                problems = ["expected no steps"] if case.get("no_calls") and got else check(got, case["expect"])
                ok += not problems
                if problems:
                    out.misses.append((case["utterance"], "; ".join(problems)))
            out.rows.append(
                Row(
                    case["utterance"],
                    case["level"],
                    case.get("pending"),
                    ok,
                    valid,
                    grammar,
                    seconds / max(runs, 1),
                    tokens,
                )
            )
        out.dispatched = sum(1 for h in session.history if h.via == "assistant")
    return out


def _probe_ollama(session: Session) -> None:
    """Exit with a clear message, before any case runs, when the Ollama server can't be reached."""
    from netstead.llm import LLMError

    try:
        session.llm.provider("ollama").list_models()
    except LLMError as exc:
        url = session.settings.llm.ollama.base_url
        raise SystemExit(f"Ollama isn't reachable at {url} ({exc}); start it with `ollama serve`") from None


def report(result: EvalResult) -> str:
    """The table, the totals, the breakdown by level, the pending cases and the misses, as text."""
    runs = result.runs
    lines = [f"{'request':64} {'level':8} correct  valid  s/plan"]
    for row in result.rows:
        mark = f" (pending: {row.pending})" if row.pending else ""
        lines.append(
            f"{row.utterance[:64]:64} {row.level:8} {row.correct:>4}/{runs} {row.valid:>4}/{runs} "
            f"{row.seconds:7.2f}{mark}"
        )
    today = [r for r in result.rows if not r.pending]
    pending = [r for r in result.rows if r.pending]
    lines.append("")
    lines.append(
        f"today: {_score(today, runs)}, valid {sum(r.valid for r in today)}/{len(today) * runs}, "
        f"repairs {result.repairs}, keys left out {result.ignored}, splits {result.split}, "
        f"tokens {result.tokens:,}, dispatched by the assistant {result.dispatched}"
    )
    if pending:
        lines.append(f"pending: {_score(pending, runs)} (waiting for a scope capability; not in the headline)")
    lines.append("")
    lines.append(f"{'level':8} {'cases':>5} {'today':>12} {'pending':>12} {'grammar':>8} {'s/plan':>7} {'tokens':>8}")
    for level in LEVELS:
        rows = [r for r in result.rows if r.level == level]
        if not rows:
            continue
        mean = sum(r.seconds for r in rows) / len(rows)
        lines.append(
            f"{level:8} {len(rows):>5} {_score([r for r in rows if not r.pending], runs):>12} "
            f"{_score([r for r in rows if r.pending], runs):>12} {sum(r.grammar for r in rows):>8} "
            f"{mean:7.2f} {sum(r.tokens for r in rows):>8,}"
        )
    lines += [f"  MISS {utterance!r}: {why}" for utterance, why in result.misses]
    return "\n".join(lines)


def _score(rows: list[Row], runs: int) -> str:
    """``correct/plans (percent)`` over ``rows``, or a dash when there are none."""
    n = len(rows) * runs
    if not n:
        return "-"
    correct = sum(r.correct for r in rows)
    return f"{correct}/{n} ({100 * correct / n:.0f}%)"


def _args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument(
        "--provider", required=True, help="stub (the offline grammar), ollama, anthropic, openai or gemini"
    )
    parser.add_argument("--model", help="model id (default: the one selections use)")
    parser.add_argument("--runs", type=int, default=3, help="plans per request (default 3)")
    parser.add_argument("--eval-set", type=Path, default=EVAL_SET)
    parser.add_argument(
        "--grammar-first",
        action="store_true",
        help="let the offline grammar answer what it reads first, as the app does",
    )
    parser.add_argument("--level", choices=LEVELS, action="append", help="only these levels (repeatable)")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """Run the eval and print the table; exit 0 (it measures, it doesn't gate)."""
    args = _args(argv)
    overrides = {"select.provider": args.provider, **({"select.model": args.model} if args.model else {})}
    cases = [c for c in load_cases(args.eval_set) if not args.level or c["level"] in args.level]
    runs = 1 if args.provider == "stub" else args.runs  # the grammar gives the same plan every time
    print(report(run_eval(cases, runs=runs, overrides=overrides, grammar_first=args.grammar_first)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
