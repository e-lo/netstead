"""The setup machine probe: every fact is monkeypatchable and no test touches the network."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from netstead.llm.errors import ProviderTimeout, ProviderUnavailable, RemoteNotAllowed
from netstead.setup import probe as P

real_container_kind = P.container_kind


class FakeRegistry:
    def __init__(self, models: list[str] | Exception, keyring: bool = True) -> None:
        self._models = models
        self.secrets = SimpleNamespace(keyring_available=keyring)

    def base_url(self, name: str) -> str:
        return "http://localhost:11434"

    def models(self, name: str) -> list[dict[str, Any]]:
        if isinstance(self._models, Exception):
            raise self._models
        return [{"id": m} for m in self._models]


def settings(host: str = "127.0.0.1") -> Any:
    return SimpleNamespace(app=SimpleNamespace(host=host))


@pytest.fixture(autouse=True)
def quiet_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(P, "ram_gb", lambda: 16.0)
    monkeypatch.setattr(P, "gpu", lambda: (None, None))
    monkeypatch.setattr(P, "ollama_installed", lambda: True)
    monkeypatch.setattr(P, "container_kind", lambda root=Path("/"): None)


def test_ollama_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(P, "ollama_installed", lambda: False)
    result = P.probe(settings(), FakeRegistry(ProviderUnavailable("ollama", "refused")))
    assert (result.ollama.installed, result.ollama.running) == (False, False)


def test_ollama_installed_not_running() -> None:
    result = P.probe(settings(), FakeRegistry(ProviderUnavailable("ollama", "connection refused")))
    assert (result.ollama.installed, result.ollama.running) == (True, False)
    assert result.ollama.error


def test_ollama_running_lists_models() -> None:
    state = P.probe(settings(), FakeRegistry(["qwen3:8b", "llama3.2"])).ollama
    assert (state.running, state.models, state.error) == (True, ("qwen3:8b", "llama3.2"), None)
    assert state.base_url == "http://localhost:11434"


def test_ollama_hang_times_out() -> None:
    state = P.probe(settings(), FakeRegistry(ProviderTimeout("ollama", "slow"))).ollama
    assert state.running is False
    assert state.error == "timed out"


def test_ollama_remote_not_allowed_reports_not_running() -> None:
    state = P.probe(settings(), FakeRegistry(RemoteNotAllowed("ollama"))).ollama
    assert state.running is False
    assert "allow_remote" in (state.error or "")


def test_container_detected_from_marker_files(tmp_path: Path) -> None:
    assert real_container_kind(tmp_path) is None
    (tmp_path / ".dockerenv").touch()
    assert real_container_kind(tmp_path) == "docker"
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / ".containerenv").touch()
    assert real_container_kind(tmp_path) == "podman"


def test_ram_unknown_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    monkeypatch.setattr(P, "_ram_bytes_posix", lambda: None)
    monkeypatch.setattr(P, "_ram_bytes_windows", lambda: None)
    assert P.ram_gb() is None


def test_exposed_follows_bind_host() -> None:
    assert P.probe(settings("127.0.0.1"), FakeRegistry([])).exposed is False
    assert P.probe(settings("0.0.0.0"), FakeRegistry([])).exposed is True


def test_disk_free_uses_nearest_existing_parent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("OLLAMA_MODELS", str(tmp_path / "not" / "yet"))
    assert (P.probe(settings(), FakeRegistry([])).disk_free_gb or 0) > 0


def test_probe_dict_has_no_secret_fields() -> None:
    data = P.probe(settings(), FakeRegistry(["m"])).to_dict()
    assert not [k for k in _keys(data) if "key" in k.lower().replace("keyring", "") or "token" in k.lower()]
    json.dumps(data)


def _keys(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [*value, *(k for v in value.values() for k in _keys(v))]
    return []
