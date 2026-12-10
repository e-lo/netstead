from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

import pytest
from netstead.setup.state import OnboardingState, load_state, save_state, state_path, state_writable

_permissions_unenforced = sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0)
needs_permissions = pytest.mark.skipif(_permissions_unenforced, reason="file permissions do not bind here")


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    return {"NETSTEAD_CONFIG_DIR": str(tmp_path / "cfg")}


def test_state_path_sits_next_to_user_config(env: dict[str, str]) -> None:
    assert state_path(env) == Path(env["NETSTEAD_CONFIG_DIR"]) / "onboarding.json"


def test_missing_file_is_first_launch(env: dict[str, str]) -> None:
    assert load_state(env) is None


def test_round_trip(env: dict[str, str]) -> None:
    state = OnboardingState(setup="waiting", waiting_on="ollama", tours={"click": "step:2", "chat": "done"})
    assert save_state(state, env) is True
    assert load_state(env) == state
    assert not [p for p in state_path(env).parent.iterdir() if p.suffix == ".tmp"]


def test_defaults() -> None:
    state = OnboardingState()
    assert (state.version, state.setup, state.waiting_on) == (1, None, None)
    assert state.tours == {"click": None, "chat": None}


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", '"x"'])
def test_corrupt_file_loads_as_none_with_warning(
    env: dict[str, str], content: str, caplog: pytest.LogCaptureFixture
) -> None:
    path = state_path(env)
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert load_state(env) is None
    assert "onboarding state" in caplog.text


def test_unknown_keys_ignored(env: dict[str, str]) -> None:
    path = state_path(env)
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"setup": "done", "future": 1, "tours": {"click": "done", "other": "done"}}), encoding="utf-8"
    )
    state = load_state(env)
    assert state == OnboardingState(setup="done", tours={"click": "done", "chat": None})


@pytest.mark.parametrize("bad", ["finished", "step:", "step:x", "", 3, ["done"]])
def test_bad_tour_value_drops_to_none(bad: object) -> None:
    state = OnboardingState.from_dict({"tours": {"click": bad, "chat": "skipped"}})
    assert state.tours == {"click": None, "chat": "skipped"}


def test_unknown_setup_and_waiting_on_drop_to_none() -> None:
    state = OnboardingState.from_dict({"setup": "later", "waiting_on": "disk", "tours": "nope"})
    assert state == OnboardingState()


def test_to_dict_from_dict_round_trip() -> None:
    state = OnboardingState(setup="skipped", tours={"click": "step:0", "chat": None})
    assert OnboardingState.from_dict(state.to_dict()) == state


@needs_permissions
def test_save_state_false_when_dir_read_only(env: dict[str, str]) -> None:
    directory = Path(env["NETSTEAD_CONFIG_DIR"])
    directory.mkdir()
    directory.chmod(0o500)
    try:
        assert save_state(OnboardingState(), env) is False
    finally:
        directory.chmod(0o700)


def test_state_writable_creates_dir(env: dict[str, str]) -> None:
    assert state_writable(env) is True
    assert Path(env["NETSTEAD_CONFIG_DIR"]).is_dir()


@needs_permissions
def test_state_writable_false_when_read_only(env: dict[str, str]) -> None:
    directory = Path(env["NETSTEAD_CONFIG_DIR"])
    directory.mkdir()
    directory.chmod(0o500)
    try:
        assert state_writable(env) is False
    finally:
        directory.chmod(0o700)
