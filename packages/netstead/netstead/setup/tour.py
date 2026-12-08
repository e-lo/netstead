"""The click tour's sample: a copy of the bundled Leavenworth network, opened in place or in a tour-only process.

The tour never touches the user's data or the packaged files. With nothing open it runs in this Workbench on a copy
in a temporary folder (:func:`start_in_place`, undone by :func:`end_tour`). With a network open it runs in a second
Workbench process, ``netstead app --tour`` on a free loopback port (:func:`spawn_tour_process`), which opens its own
copy and exits when its tab has been gone for :data:`TOUR_IDLE_S` seconds.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from netstead.fixtures import leavenworth

if TYPE_CHECKING:
    from netstead.workbench.session import Session

__all__ = [
    "START_TIMEOUT_S",
    "TOUR_IDLE_S",
    "TourRun",
    "copy_sample",
    "end_tour",
    "free_port",
    "spawn_tour_process",
    "start_in_place",
    "tour_url",
    "wait_until_listening",
]

#: A tour-only process exits after this many seconds with no browser tab on its event stream (and as long after
#: it starts, if no tab ever connects).
TOUR_IDLE_S = 60.0

#: How long ``/api/setup/tour/start`` waits for a tour-only process to accept connections.
START_TIMEOUT_S = 30.0

_CARDS_PLUGIN = "project_cards"
_LABEL = "Leavenworth (tour)"
#: The tour's temporary folders start with this; the Workbench keeps them out of Recent networks (recents.js).
_FOLDER_PREFIX = "netstead-tour-"
_RUN_CLI = "from netstead.cli.app import app; app()"


@dataclass
class TourRun:
    """The tour's copy in a session: its temporary folder and the network opened from it.

    ``previous_catalog`` is the cards catalog folder that was open before the tour's (reopened when it ends).
    ``stop_process`` is set in a tour-only process: ending the tour calls it to shut that process down.
    """

    folder: Path
    net_id: str
    previous_catalog: str | None = None
    stop_process: Callable[[], None] | None = None


def copy_sample(dest: Path) -> Path:
    """Copy the bundled Leavenworth CSVs into ``dest/leavenworth``, make an empty ``dest/cards``; return the former."""
    net = dest / "leavenworth"
    net.mkdir(parents=True)
    for csv in sorted(leavenworth.csv_dir().glob("*.csv")):
        shutil.copyfile(csv, net / csv.name)  # contents only: never the package files' modes
    (dest / "cards").mkdir()
    return net


def make_tour_folder() -> Path:
    """A new temporary folder holding a copy of the sample (``netstead-tour-*``)."""
    folder = Path(tempfile.mkdtemp(prefix=_FOLDER_PREFIX)).resolve()
    try:
        copy_sample(folder)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return folder


def open_tour(session: Session, folder: Path) -> TourRun:
    """Open the copy in ``folder`` in ``session`` (and its cards folder as the catalog, if the plugin is loaded).

    ``folder`` must already be inside ``io.allowed_roots``.
    """
    from netstead.workbench.actions import OpenNetwork

    previous = _open_catalog_path(session)
    result = session.dispatch(OpenNetwork(source=str(folder / "leavenworth"), label=_LABEL))
    run = TourRun(folder=folder, net_id=result["net_id"], previous_catalog=previous)
    if _CARDS_PLUGIN in session.plugins:
        session.dispatch({"type": f"{_CARDS_PLUGIN}.open_catalog", "path": str(folder / "cards")})
    return run


def start_in_place(session: Session) -> TourRun:
    """Copy the sample to a temporary folder, allow that folder for this session and open it; return the run."""
    folder = make_tour_folder()
    try:
        session.allow_root(folder)
        return open_tour(session, folder)
    except BaseException:
        session.forget_root(folder)
        shutil.rmtree(folder, ignore_errors=True)
        raise


def end_tour(session: Session, run: TourRun) -> None:
    """Close the tour's network, reopen the catalog it replaced, and remove its folder from disk and the roots."""
    from netstead.workbench.actions import CloseNetwork

    try:
        if run.net_id in session.registry.ids():
            session.dispatch(CloseNetwork(net_id=run.net_id))
        if run.previous_catalog is not None and _CARDS_PLUGIN in session.plugins:
            session.dispatch({"type": f"{_CARDS_PLUGIN}.open_catalog", "path": run.previous_catalog})
    finally:
        session.forget_root(run.folder)
        shutil.rmtree(run.folder, ignore_errors=True)


def _open_catalog_path(session: Session) -> str | None:
    if _CARDS_PLUGIN not in session.plugins:
        return None
    state: Any = session.state().get("plugins", {}).get(_CARDS_PLUGIN) or {}
    catalog = state.get("catalog") if isinstance(state, dict) else None
    return catalog.get("path") if isinstance(catalog, dict) else None


def free_port() -> int:
    """A port on 127.0.0.1 nothing is listening on now (the OS picks it)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def tour_url(port: int) -> str:
    """The URL a browser opens to run the click tour in the tour-only process on ``port``."""
    return f"http://127.0.0.1:{port}/?tour=click"


def spawn_tour_process(port: int) -> subprocess.Popen[bytes]:
    """Start ``netstead app --tour --port <port>`` with this process's environment (so the same config dir).

    Runs the CLI as the ``netstead`` script does (``netstead.cli.app:app``) under this interpreter: the package has
    no ``__main__``, and ``-m netstead.cli.app`` warns as ``netstead.cli`` imports that module first.
    """
    args = [sys.executable, "-c", _RUN_CLI, "app", "--tour", "--port", str(port)]
    # ``close_fds=False`` with an absolute executable lets subprocess use posix_spawn: forking this multithreaded
    # server (DuckDB, uvicorn) on macOS can crash the child before it execs. Our own fds are non-inheritable anyway.
    proc = subprocess.Popen(
        args,
        env=dict(os.environ),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=False,
    )
    # Reap it as soon as it exits (its tab closed), so it never lingers as a zombie of this server.
    threading.Thread(target=proc.wait, name=f"tour-process-{port}", daemon=True).start()
    return proc


def wait_until_listening(port: int, proc: subprocess.Popen[bytes], timeout: float = START_TIMEOUT_S) -> None:
    """Return once 127.0.0.1:``port`` accepts connections; raise ``RuntimeError`` if ``proc`` exits or time runs out."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"the tour Workbench stopped as it started (exit code {proc.returncode})")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.2)
    proc.terminate()
    raise RuntimeError(f"the tour Workbench did not start within {timeout:.0f} s")
