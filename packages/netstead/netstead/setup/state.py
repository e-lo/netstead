"""Onboarding state file: whether setup and the tours have been done, next to the user config."""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

from netstead.config import user_config_path

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = ["OnboardingState", "load_state", "save_state", "state_path", "state_writable"]

_log = logging.getLogger(__name__)

SetupStatus = Literal["done", "skipped", "waiting"]
WaitingOn = Literal["ollama", "key"]

_SETUP_VALUES = ("done", "skipped", "waiting")
_WAITING_VALUES = ("ollama", "key")
_TOUR_VALUE = re.compile(r"done|skipped|step:\d+")


def _default_tours() -> dict[str, str | None]:
    return {"click": None, "chat": None}


@dataclass
class OnboardingState:
    """What the user has finished; ``tours`` values are ``done``, ``skipped``, ``step:<n>`` or None."""

    version: int = 1
    setup: SetupStatus | None = None
    waiting_on: WaitingOn | None = None
    tours: dict[str, str | None] = field(default_factory=_default_tours)

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-ready form written to disk and served by the API."""
        return {
            "version": self.version,
            "setup": self.setup,
            "waiting_on": self.waiting_on,
            "tours": dict(self.tours),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> OnboardingState:
        """Build a state from loose data: unknown keys are ignored and bad values drop to None."""
        setup = data.get("setup")
        waiting_on = data.get("waiting_on")
        version = data.get("version")
        tours = _default_tours()
        raw_tours = data.get("tours")
        if isinstance(raw_tours, dict):
            for name in tours:
                value = raw_tours.get(name)
                if isinstance(value, str) and _TOUR_VALUE.fullmatch(value):
                    tours[name] = value
        return cls(
            version=version if isinstance(version, int) and not isinstance(version, bool) else 1,
            setup=cast("SetupStatus", setup) if setup in _SETUP_VALUES else None,
            waiting_on=cast("WaitingOn", waiting_on) if waiting_on in _WAITING_VALUES else None,
            tours=tours,
        )


def state_path(environ: Mapping[str, str] | None = None) -> Path:
    """Return the onboarding state file path, beside the user config file."""
    return user_config_path(environ).parent / "onboarding.json"


def load_state(environ: Mapping[str, str] | None = None) -> OnboardingState | None:
    """Return the saved state, or None on first launch (missing or unreadable file)."""
    path = state_path(environ)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        _log.warning("ignoring unreadable onboarding state %s: %s", path, exc)
        return None
    if not isinstance(data, dict):
        _log.warning("ignoring onboarding state %s: not a JSON object", path)
        return None
    return OnboardingState.from_dict(data)


def save_state(state: OnboardingState, environ: Mapping[str, str] | None = None) -> bool:
    """Write the state atomically; False when the directory cannot be written."""
    path = state_path(environ)
    tmp_name: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, prefix=".onboarding-", suffix=".tmp", delete=False
        ) as tmp:
            tmp_name = tmp.name
            json.dump(state.to_dict(), tmp, indent=2)
            tmp.write("\n")
        os.replace(tmp_name, path)
    except OSError as exc:
        _log.warning("could not save onboarding state %s: %s", path, exc)
        if tmp_name:
            Path(tmp_name).unlink(missing_ok=True)
        return False
    return True


def state_writable(environ: Mapping[str, str] | None = None) -> bool:
    """True when the state file's directory exists (it is created if missing) and is writable."""
    directory = state_path(environ).parent
    try:
        directory.mkdir(parents=True, exist_ok=True)
        return os.access(directory, os.W_OK)
    except OSError:
        return False
