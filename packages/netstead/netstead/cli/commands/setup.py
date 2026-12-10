"""``netstead setup``: the terminal version of the Workbench's first-run wizard.

Shows what this machine can run and which local models fit it, asks the four settings questions (what may
leave this machine, spending limits, where networks are and the save format, the GMNS version), writes only
the answers that changed to the user config file, and records that setup is done. It never installs anything
and never takes a key: ``netstead llm set-key`` does that.
"""

from __future__ import annotations

import json
from typing import Any

import click
import typer

__all__ = ["register"]

_LEAVE_CHOICES = (
    "nothing leaves this machine",
    "requests to my chosen cloud provider",
    "requests and project notes",
)


def _registry_and_settings() -> tuple[Any, Any]:
    from netstead.config import SettingsError, load_settings
    from netstead.llm import build_registry

    try:
        settings = load_settings().settings
    except SettingsError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from None
    return build_registry(settings), settings


def _model_text(model: Any) -> str:
    if model is None:
        return "none"
    size = f", about {model.size_gb:g} GB" if model.size_gb else ""
    return f"{model.label} ({model.id}{size})"


def _echo_probe(found: Any, rec: Any) -> None:
    ram = f"{found.ram_gb:g} GB" if found.ram_gb is not None else "unknown"
    typer.echo(f"This machine: {found.os} {found.arch}, memory {ram}, GPU {found.gpu or 'none found'}")
    ollama = found.ollama
    state = "running" if ollama.running else ("installed, not running" if ollama.installed else "not installed")
    typer.echo(f"Ollama: {state}" + (f", {len(ollama.models)} model(s)" if ollama.running else ""))
    typer.echo(f"Recommended local model for selections: {_model_text(rec.intent)}")
    if rec.plan is not None:
        typer.echo(f"Recommended local model for plans: {_model_text(rec.plan)}")
    typer.echo(rec.reason)


def _leave_level(llm: Any) -> int:
    if not llm.allow_remote:
        return 1
    return 3 if llm.quality.project_context == "on" else 2


def _ask_float(label: str, current: float | None, *, removable: bool) -> float | None:
    """Ask for a USD amount; blank keeps ``current``. Asks again on bad input.

    With ``removable``, ``none`` removes the limit (``None``); otherwise only an amount is accepted.
    """
    default = "" if current is None else f"{current:g}"
    retry = "enter a dollar amount of 0 or more" + (", or 'none' to remove the limit" if removable else "")
    while True:
        text = str(typer.prompt(label, default=default, show_default=bool(default))).strip()
        if not text:
            return current
        if removable and text.lower() == "none":
            return None
        try:
            value = float(text)
        except ValueError:
            value = -1.0
        if value >= 0:
            return value
        typer.echo(retry)


def _ask_settings(registry: Any, settings: Any) -> dict[str, Any]:
    """Ask the four settings questions; return ``{dotted key: new value}`` for the answers that changed."""
    llm = settings.llm
    changes: dict[str, Any] = {}

    typer.echo("\nWhat may leave this machine?")
    for number, text in enumerate(_LEAVE_CHOICES, start=1):
        typer.echo(f"  {number}. {text}")
    current = _leave_level(llm)
    answer = int(typer.prompt("Choose 1, 2 or 3", type=click.IntRange(1, 3), default=current))
    if answer != current:
        if (answer != 1) != llm.allow_remote:
            changes["llm.allow_remote"] = answer != 1
        if answer == 3:
            changes["llm.quality.project_context"] = "on"
        elif llm.quality.project_context == "on":
            changes["llm.quality.project_context"] = "auto"

    provider = settings.select.provider
    info = registry.catalog[provider] if provider in registry.catalog.names() else None
    if info is not None and info.kind == "remote":
        assistant = settings.assistant
        typer.echo(f"\nSpending limits for {info.label} (US dollars)")
        guard = _ask_float("Ask before a single request costs more than", assistant.cost_guard_usd, removable=False)
        if guard is not None and guard != assistant.cost_guard_usd:
            changes["assistant.cost_guard_usd"] = guard
        cap = _ask_float("Monthly cap ('none' to remove)", assistant.monthly_cap_usd, removable=True)
        if cap != assistant.monthly_cap_usd:
            changes["assistant.monthly_cap_usd"] = cap
        if not registry.secrets.status(registry.slot(provider))["configured"]:
            typer.echo(f"No {info.label} key is stored yet. Add one with: netstead llm set-key {provider}")

    typer.echo("\nWhere your networks are, and how to save them")
    roots_now = ", ".join(settings.io.allowed_roots)
    roots = str(
        typer.prompt(
            "Folders netstead may read and write (comma-separated; blank for your home folder)",
            default=roots_now,
            show_default=bool(roots_now),
        )
    )
    new_roots = [part.strip() for part in roots.split(",") if part.strip()]
    if new_roots != settings.io.allowed_roots:
        changes["io.allowed_roots"] = new_roots
    fmt = typer.prompt(
        "Save format", type=click.Choice(["csv", "parquet", "duckdb", "zip"]), default=settings.io.default_format
    )
    if fmt != settings.io.default_format:
        changes["io.default_format"] = fmt

    from netstead.spec import SUPPORTED_SPECS

    spec = typer.prompt("GMNS spec version", type=click.Choice(list(SUPPORTED_SPECS)), default=settings.io.spec_version)
    if spec != settings.io.spec_version:
        changes["io.spec_version"] = spec
    return changes


def _print_budget_note(registry: Any, settings: Any, provider: str | None, model: str | None) -> None:
    from netstead.setup.notes import Usage, budget_note

    if not provider or not model:
        typer.echo("error: --budget-note needs --provider and --model", err=True)
        raise typer.Exit(2)
    if provider not in registry.catalog.names():
        typer.echo(
            f"error: unknown provider {provider!r}; choose one of: {', '.join(registry.catalog.names())}", err=True
        )
        raise typer.Exit(1)
    info = registry.catalog[provider]
    if info.kind == "local":
        typer.echo(f"error: {info.label} runs on this machine; a budget note is for cloud providers", err=True)
        raise typer.Exit(1)
    chosen = info.model(model)
    if chosen is None:
        typer.echo(f"error: unknown model {model!r} for {info.label}", err=True)
        raise typer.Exit(1)
    typer.echo(budget_note(info, chosen, Usage(), settings.assistant, registry.disclosure(provider)))


def register(app: typer.Typer) -> None:
    """Register the ``setup`` command on ``app``."""

    @app.command(name="setup")
    def setup(
        it_note_out: bool = typer.Option(False, "--it-note", help="Print the note that asks IT to install Ollama."),
        budget_note_out: bool = typer.Option(
            False,
            "--budget-note",
            help="Print the note that asks a manager to approve an API key (needs --provider and --model).",
        ),
        provider: str = typer.Option(None, "--provider", help="Cloud provider for --budget-note."),
        model: str = typer.Option(None, "--model", help="Model id for --budget-note."),
        json_out: bool = typer.Option(
            False, "--json", help="Print the machine probe and recommendation as JSON; ask nothing."
        ),
    ) -> None:
        """Check this machine, choose settings and finish first-run setup.

        Without flags it prints what this machine can run, asks four questions (press Enter to keep each
        current value) and saves only what changed. It installs nothing and never asks for a key.
        """
        from netstead.config import SettingsError, save_setting
        from netstead.setup.notes import it_note
        from netstead.setup.probe import probe
        from netstead.setup.recommend import recommend
        from netstead.setup.state import OnboardingState, load_state, save_state

        if budget_note_out and not (provider and model):
            typer.echo("error: --budget-note needs --provider and --model", err=True)
            raise typer.Exit(2)
        registry, settings = _registry_and_settings()
        if budget_note_out:
            _print_budget_note(registry, settings, provider, model)
            if not it_note_out and not json_out:
                return
        found = probe(settings, registry)
        rec = recommend(found, registry.catalog)
        if json_out:
            body = {
                "probe": found.to_dict(),
                "recommendation": {
                    "intent": None
                    if rec.intent is None
                    else {"id": rec.intent.id, "label": rec.intent.label, "size_gb": rec.intent.size_gb},
                    "plan": None
                    if rec.plan is None
                    else {"id": rec.plan.id, "label": rec.plan.label, "size_gb": rec.plan.size_gb},
                    "reason": rec.reason,
                },
            }
            typer.echo(json.dumps(body, indent=2))
            return
        if it_note_out:
            typer.echo(it_note(found, rec.intent))
            return

        _echo_probe(found, rec)
        changes = _ask_settings(registry, settings)
        try:
            for key, value in changes.items():
                save_setting(key, value, scope="user")
        except SettingsError as exc:
            typer.echo(f"error: {exc}", err=True)
            raise typer.Exit(1) from None
        state = load_state() or OnboardingState()
        state.setup, state.waiting_on = "done", None
        if not save_state(state):
            typer.echo("warning: could not save the setup state; setup will be offered again", err=True)
        typer.echo(
            "\nSaved: " + (", ".join(f"{k} = {v!r}" for k, v in changes.items()) if changes else "no setting changed")
        )
        typer.echo("Setup done.")
