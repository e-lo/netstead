"""Netstead Workbench: one live session served as a local web app (``netstead app``).

``Session`` is the action bus; ``build_app``/``serve`` need the ``[server]``
extra (FastAPI + uvicorn) and are imported lazily so ``Session`` works without it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .actions import (
    AddRows,
    BuildNetwork,
    ClearSelection,
    CloseNetwork,
    DeleteRows,
    DeleteSelection,
    EditCells,
    Filter,
    FilterCond,
    Navigate,
    OpenNetwork,
    PinAnchor,
    RecordRef,
    RedoEdit,
    RunValidation,
    SaveNetwork,
    SaveSelection,
    Select,
    SetActiveNetwork,
    SetSetting,
    Style,
    UndoEdit,
    UseSelection,
)
from .area import BboxArea, PlaceArea, PointArea
from .errors import ActionError, ApprovalRequired, JobCancelled, NotSupportedYet, PathNotAllowed
from .session import Session

if TYPE_CHECKING:
    from fastapi import FastAPI

__all__ = [
    "ActionError",
    "AddRows",
    "ApprovalRequired",
    "BboxArea",
    "BuildNetwork",
    "ClearSelection",
    "CloseNetwork",
    "DeleteRows",
    "DeleteSelection",
    "EditCells",
    "Filter",
    "FilterCond",
    "JobCancelled",
    "Navigate",
    "NotSupportedYet",
    "OpenNetwork",
    "PathNotAllowed",
    "PinAnchor",
    "PlaceArea",
    "PointArea",
    "RecordRef",
    "RedoEdit",
    "RunValidation",
    "SaveNetwork",
    "SaveSelection",
    "Select",
    "Session",
    "SetActiveNetwork",
    "SetSetting",
    "Style",
    "UndoEdit",
    "UseSelection",
    "build_app",
    "serve",
]


def build_app(session: Session) -> FastAPI:
    """Return the workbench FastAPI app over ``session``."""
    from .server import build_app as _build_app

    return _build_app(session)


def serve(session: Session, *, idle_s: float | None = None) -> None:
    """Serve ``session`` with uvicorn at ``settings.app.host:port`` (blocks).

    With ``idle_s`` (a tour-only Workbench) the server stops once no browser tab has held its event stream for
    that long, and ending the tour (``session.tour``) stops it at once.
    """
    import uvicorn

    from .server import IdleWatch

    app_settings = session.settings.app
    app = build_app(session)
    if idle_s is None:
        uvicorn.run(app, host=app_settings.host, port=app_settings.port)
        return
    # An open event stream never ends by itself: cap the wait for connections when stopping.
    server = uvicorn.Server(
        uvicorn.Config(app, host=app_settings.host, port=app_settings.port, timeout_graceful_shutdown=2)
    )

    def stop() -> None:
        server.should_exit = True

    if session.tour is not None:
        session.tour.stop_process = stop
    watch = IdleWatch(session.events, idle_s=idle_s, on_idle=stop)
    watch.start()
    try:
        server.run()
    finally:
        watch.stop()
