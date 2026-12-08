"""``netstead doctor`` — environment + install smoke checks (issue #87).

NB: this is an **install doctor**, not a network doctor — it checks
your Python install + vendored specs + optional extras. To diagnose
a specific GMNS network, use ``netstead validate <path>`` (spec /
schema / FK checks) or ``netstead quality <path>`` (data-quality rules).
"""

from __future__ import annotations

import os
import sys

import typer
from corral.cli.render import render_table

from netstead import Network
from netstead.extras_probe import EXTRA_PROBES, probe_extra
from netstead.spec import SUPPORTED_SPECS, load_gmns_spec

__all__ = ["register"]


#: Minimum supported Python — kept in lockstep with pyproject ``requires-python``.
#: Lifted to a constant so ``_check_python_version`` can format both the
#: comparison and the message from one source of truth.
_MIN_PYTHON: tuple[int, int] = (3, 11)


def register(app: typer.Typer) -> None:
    """Register the ``doctor`` command on ``app``."""

    @app.command(name="doctor")
    def doctor(
        json_out: bool = typer.Option(False, "--json", help="Emit checks as a JSON array."),
    ) -> None:
        r"""Check your netstead install — Python version, extras, vendored specs.

        \b
        This is an INSTALL doctor, not a network doctor. To diagnose a
        specific GMNS network, use:

          netstead validate <path>    spec / schema / FK / sync-state checks
          netstead quality  <path>    data-quality rules (high speed on residential, etc.)
          netstead info     <path>    table list + row counts

        Exits non-zero on any install failure.
        """
        checks: list[dict[str, object]] = [
            _check_python_version(),
            *_check_optional_extras(),
            *_check_spec_versions(),
            _check_leavenworth_loads(),
            _check_auto_approve_env(),
            *_check_ai_readiness(),
        ]
        render_table(checks, json_out=json_out, title="netstead doctor")
        if any(not c["ok"] for c in checks):
            raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# doctor check helpers
# ---------------------------------------------------------------------------


def _check_python_version() -> dict[str, object]:
    """Verify Python is at or above :data:`_MIN_PYTHON` — matches pyproject ``requires-python``."""
    ver = sys.version_info
    min_str = ".".join(str(p) for p in _MIN_PYTHON)
    ok = (ver.major, ver.minor) >= _MIN_PYTHON
    return {
        "name": "python_version",
        "ok": ok,
        "detail": f"{ver.major}.{ver.minor}.{ver.micro} ({'>=' + min_str if ok else 'requires >=' + min_str})",
    }


def _check_optional_extras() -> list[dict[str, object]]:
    """Probe each optional [extra] for importability. Adds ``installed: bool`` to each check.

    Schema (per check)::

        {
            "name": "extra:<extra-name>[<module>]",
            "ok": bool,         # True = check passed (importable OR allowed-absent)
            "installed": bool,  # True = the module was importable; False = absent
            "detail": str,      # human-readable status
        }

    All optional extras have ``ok=True`` regardless of installed state — being
    absent is not a failure for an OPTIONAL extra. But agents reading ``--json``
    can now branch on ``installed`` to find what's actually present (the literal
    presence/absence signal previously hidden inside the ``detail`` string).
    """
    out: list[dict[str, object]] = []
    for extra, module in EXTRA_PROBES:
        installed, error = probe_extra(module)
        if installed:
            out.append(
                {
                    "name": f"extra:{extra}[{module}]",
                    "ok": True,
                    "installed": True,
                    "detail": "importable",
                }
            )
        else:
            out.append(
                {
                    "name": f"extra:{extra}[{module}]",
                    "ok": True,  # optional — absence is not a failure
                    "installed": False,
                    "detail": f"not installed ({error}); install with `uv sync --extra {extra}`",
                }
            )
    return out


def _check_spec_versions() -> list[dict[str, object]]:
    """Each vendored spec version must parse without error."""
    out: list[dict[str, object]] = []
    for version in SUPPORTED_SPECS:
        try:
            pkg = load_gmns_spec(version)
            out.append(
                {
                    "name": f"spec:{version}",
                    "ok": True,
                    "detail": f"{len(pkg.resources)} resources",
                }
            )
        except Exception as exc:  # pragma: no cover - vendored data is checked in
            out.append({"name": f"spec:{version}", "ok": False, "detail": f"{exc.__class__.__name__}: {exc}"})
    return out


def _check_leavenworth_loads() -> dict[str, object]:
    """Smoke test: the Leavenworth fixture should load + report a link table."""
    try:
        from netstead.fixtures import leavenworth

        net = Network.from_source(leavenworth.csv_dir())
        link_count = net.safe_count("link")
        return {
            "name": "fixture:leavenworth",
            "ok": link_count is not None and link_count > 0,
            "detail": f"loaded {link_count} links from csv fixture",
        }
    except Exception as exc:
        return {
            "name": "fixture:leavenworth",
            "ok": False,
            "detail": f"{exc.__class__.__name__}: {exc}",
        }


def _check_auto_approve_env() -> dict[str, object]:
    """Informational: report whether CORRAL_AUTO_APPROVE is set."""
    value = os.environ.get("CORRAL_AUTO_APPROVE")
    return {
        "name": "env:CORRAL_AUTO_APPROVE",
        "ok": True,  # informational only
        "detail": f"set to {value!r}" if value is not None else "unset (interactive consent required)",
    }


def _check_ai_readiness() -> list[dict[str, object]]:
    """Report (never fail) whether the natural-language features can run: Ollama, a model, a key, a keyring.

    Uses the setup probe, which only looks at this machine (the local Ollama's model list).
    """
    names = ("ai_ollama_installed", "ai_ollama_running", "ai_model_present", "ai_key_configured", "ai_keyring")
    try:
        from netstead.config import load_settings
        from netstead.llm import build_registry
        from netstead.setup.probe import probe
        from netstead.setup.recommend import recommend

        settings = load_settings().settings
        registry = build_registry(settings)
        found = probe(settings, registry)
        rec = recommend(found, registry.catalog)
        provider = settings.select.provider
        info = registry.catalog[provider] if provider in registry.catalog.names() else None
        if info is not None and info.kind == "remote":
            has_key = registry.secrets.status(registry.slot(provider))["configured"]
            key_detail = f"{info.label} key {'set' if has_key else 'not set; run: netstead llm set-key ' + provider}"
        else:
            key_detail = f"not needed (select.provider is {provider})"
    except Exception as exc:  # report, never fail: AI readiness is optional
        detail = f"could not check ({exc.__class__.__name__}: {exc})"
        return [{"name": n, "ok": True, "detail": detail} for n in names]

    ollama = found.ollama
    want = rec.intent.id if rec.intent else None
    if not ollama.running:
        model_detail = "unknown (Ollama is not running)"
    elif want is None:
        model_detail = f"{len(ollama.models)} installed; no model is recommended for this machine"
    else:
        have = want in ollama.models or f"{want}:latest" in ollama.models
        model_detail = f"{want} installed" if have else f"{want} not installed; run: netstead llm pull {want}"
    details = (
        "installed" if ollama.installed else "not installed (optional; https://ollama.com/download)",
        f"running, {len(ollama.models)} model(s)" if ollama.running else f"not running ({ollama.error or 'no answer'})",
        model_detail,
        key_detail,
        "available" if found.keyring else "not available; use environment variables for API keys",
    )
    return [{"name": n, "ok": True, "detail": d} for n, d in zip(names, details, strict=True)]
