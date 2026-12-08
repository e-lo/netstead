"""First-run setup routes: the machine probe and model recommendation, onboarding state, IT and budget notes.

Nothing here writes a setting or returns a key: settings changes stay on the ``set_setting`` Action, and key
status stays on ``/api/llm``. The one write is the onboarding state file (``PUT /api/setup/state``), refused
unless the server is bound to this machine.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException

from netstead.llm.catalog import ModelInfo
from netstead.setup import probe as probe_machine
from netstead.setup.notes import Usage, budget_note, it_note
from netstead.setup.recommend import recommend
from netstead.setup.state import OnboardingState, load_state, save_state, state_writable

from ..session import Session

__all__ = ["setup_router"]


def _model_dict(model: ModelInfo | None) -> dict[str, Any] | None:
    return None if model is None else {"id": model.id, "label": model.label, "size_gb": model.size_gb}


def setup_router(session: Session, *, allow_writes: bool) -> APIRouter:
    """Build the ``/api/setup`` router; ``allow_writes`` is False when the server is exposed beyond loopback."""
    router = APIRouter(prefix="/api/setup")

    # Each handler reads ``session.llm`` once (a key write swaps the registry), as the /api/llm routes do.

    @router.get("/probe")
    def get_probe() -> dict[str, Any]:
        reg = session.llm
        found = probe_machine.probe(session.settings, reg)
        rec = recommend(found, reg.catalog)
        select = session.settings.select
        return {
            "probe": found.to_dict(),
            "recommendation": {"intent": _model_dict(rec.intent), "plan": _model_dict(rec.plan), "reason": rec.reason},
            "select": {"provider": select.provider, "model": select.model},
        }

    @router.get("/state")
    def get_state() -> dict[str, Any]:
        state = load_state()
        return {
            "state": None if state is None else state.to_dict(),
            "writable": allow_writes and state_writable(),
            "exposed": not allow_writes,
        }

    @router.put("/state")
    def put_state(body: Any = Body(...)) -> dict[str, Any]:  # noqa: B008
        if not allow_writes:
            raise HTTPException(
                403,
                "Setup can only be saved when the Workbench is bound to this machine (127.0.0.1); "
                "run `netstead setup` in a terminal.",
            )
        if not isinstance(body, dict):
            raise HTTPException(400, "the onboarding state must be a JSON object")
        state = OnboardingState.from_dict(body)
        return {"state": state.to_dict(), "saved": save_state(state)}

    @router.get("/notes/it")
    def get_it_note(model: str | None = None) -> dict[str, str]:
        reg = session.llm
        info = None
        if model is not None:
            info = reg.catalog["ollama"].model(model) if "ollama" in reg.catalog.names() else None
            if info is None:
                raise HTTPException(404, f"unknown model {model!r}")
        return {"text": it_note(probe_machine.probe(session.settings, reg), info)}

    @router.get("/notes/budget")
    def get_budget_note(provider: str, model: str) -> dict[str, str]:
        reg = session.llm
        if provider not in reg.catalog.names():
            raise HTTPException(404, f"unknown provider {provider!r}")
        info = reg.catalog[provider]
        if info.kind == "local":
            raise HTTPException(400, "budget notes are for cloud providers")
        chosen = info.model(model)
        if chosen is None:
            raise HTTPException(404, f"unknown model {model!r}")
        text = budget_note(info, chosen, Usage(), session.settings.assistant, reg.disclosure(provider))
        return {"text": text}

    return router
