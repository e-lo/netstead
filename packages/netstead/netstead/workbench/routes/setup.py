"""First-run setup routes: the machine probe and model recommendation, onboarding state, IT and budget notes.

Nothing here writes a setting or returns a key: settings changes stay on the ``set_setting`` Action, and key
status stays on ``/api/llm``. The writes are the onboarding state file (``PUT /api/setup/state``) and the click
tour's start and end (``/api/setup/tour/*``), each refused unless the server is bound to this machine.
"""

from __future__ import annotations

import logging
import subprocess
import threading
from typing import Any

from fastapi import APIRouter, Body, HTTPException

from netstead.llm.catalog import ModelInfo
from netstead.setup import probe as probe_machine
from netstead.setup import tour
from netstead.setup.notes import Usage, budget_note, it_note
from netstead.setup.recommend import recommend
from netstead.setup.state import OnboardingState, load_state, save_state, state_writable

from ..errors import ActionError
from ..session import Session

__all__ = ["setup_router"]

logger = logging.getLogger(__name__)

_LOCAL_ONLY = "{what} only when the Workbench is bound to this machine (127.0.0.1)"


def _model_dict(model: ModelInfo | None) -> dict[str, Any] | None:
    return None if model is None else {"id": model.id, "label": model.label, "size_gb": model.size_gb}


def setup_router(session: Session, *, allow_writes: bool) -> APIRouter:
    """Build the ``/api/setup`` router; ``allow_writes`` is False when the server is exposed beyond loopback."""
    router = APIRouter(prefix="/api/setup")
    #: The tour-only process this server started, and its port: a second request reuses it while it runs.
    spawned: list[tuple[subprocess.Popen[bytes], int]] = []
    tour_lock = threading.Lock()  # one start or end at a time (handlers run on a thread pool)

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
                403, _LOCAL_ONLY.format(what="Setup can only be saved") + "; run `netstead setup` in a terminal."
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

    @router.post("/tour/start")
    def start_tour() -> dict[str, Any]:
        """Run the click tour on a copy of Leavenworth: here when nothing is open, else in a tour-only process."""
        if not allow_writes:
            raise HTTPException(403, _LOCAL_ONLY.format(what="The tour can start") + ".")
        with tour_lock:
            run = session.tour
            if run is not None and run.net_id in session.registry.ids():
                return {"mode": "in_place"}  # already on the tour's copy (here, or this is the tour process)
            if run is not None and run.stop_process is None:  # its network was closed by hand: clear up after it
                session.tour = None
                tour.end_tour(session, run)
            if not session.registry.ids():
                try:
                    session.tour = tour.start_in_place(session)
                except (ActionError, OSError) as exc:
                    raise HTTPException(500, f"the tour could not open its sample network: {exc}") from exc
                return {"mode": "in_place"}
            while spawned and spawned[-1][0].poll() is not None:
                spawned.pop()  # it exited (its tab closed): reaped, start another
            if not spawned:
                port = tour.free_port()
                proc = tour.spawn_tour_process(port)
                try:
                    tour.wait_until_listening(port, proc)
                except RuntimeError as exc:
                    raise HTTPException(500, str(exc)) from exc
                spawned.append((proc, port))
            return {"mode": "process", "url": tour.tour_url(spawned[-1][1])}

    @router.post("/tour/end")
    def end_tour() -> dict[str, bool]:
        """End the tour: close its copy and remove the folder; in a tour-only process, shut that process down."""
        if not allow_writes:
            raise HTTPException(403, _LOCAL_ONLY.format(what="The tour can end") + ".")
        with tour_lock:
            run, session.tour = session.tour, None
            if run is None:
                return {"ended": False}
            if run.stop_process is not None:
                run.stop_process()  # the process removes its folder as it exits
                return {"ended": True}
            try:
                tour.end_tour(session, run)
            except ActionError:  # the folder is gone either way; a failed close leaves the network open
                logger.exception("closing the tour network %r failed", run.net_id)
        return {"ended": True}

    return router
