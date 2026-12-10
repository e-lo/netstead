"""Tests for the /api/setup routes: probe and recommendation, onboarding state, notes, and no key in any body."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from netstead.llm.catalog import load_catalog
from netstead.setup import probe as P
from netstead.workbench import Session, build_app

pytestmark = pytest.mark.usefixtures("no_network")

KEY = "sk-ant-api03-SETUPKEYabcdefghijklmnop"


@pytest.fixture(autouse=True)
def quiet_machine(monkeypatch):
    monkeypatch.setattr(P, "ram_gb", lambda: 32.0)
    monkeypatch.setattr(P, "gpu", lambda: (None, None))
    monkeypatch.setattr(P, "ollama_installed", lambda: True)
    monkeypatch.setattr(P, "container_kind", lambda root=Path("/"): None)
    monkeypatch.setattr(
        P, "_ollama_state", lambda registry: P.OllamaState(True, True, ("qwen3:8b",), "http://localhost:11434", None)
    )


def make_client(tmp_path, isolated_env, fake_keyring, fake_api, **env):
    environ = {**isolated_env, **env}
    session = Session(project_dir=tmp_path, environ=environ, keyring=fake_keyring, llm_transport=fake_api.transport())
    return TestClient(build_app(session))


@pytest.fixture
def config_env(monkeypatch, isolated_env):
    for name, value in isolated_env.items():
        monkeypatch.setenv(name, value)


@pytest.fixture
def client(tmp_path, isolated_env, fake_keyring, fake_api, config_env):
    return make_client(tmp_path, isolated_env, fake_keyring, fake_api)


def test_state_is_null_on_first_launch(client):
    data = client.get("/api/setup/state").json()
    assert data["state"] is None
    assert (data["writable"], data["exposed"]) == (True, False)


def test_state_round_trips(client):
    body = {"version": 1, "setup": "done", "waiting_on": None, "tours": {"click": "step:2", "chat": None}}
    put = client.put("/api/setup/state", json=body)
    assert put.status_code == 200
    assert put.json() == {"state": body, "saved": True}
    assert client.get("/api/setup/state").json()["state"] == body


def test_state_rejects_non_object_body(client):
    assert client.put("/api/setup/state", json=[1]).status_code == 400


def test_exposed_bind_refuses_state_write(tmp_path, isolated_env, fake_keyring, fake_api, config_env):
    c = make_client(tmp_path, isolated_env, fake_keyring, fake_api, NETSTEAD_APP__HOST="0.0.0.0")
    r = c.put("/api/setup/state", json={"setup": "done"})
    assert r.status_code == 403
    assert "netstead setup" in r.json()["detail"]
    data = c.get("/api/setup/state").json()
    assert (data["writable"], data["exposed"]) == (False, True)
    assert data["state"] is None


def test_probe_returns_recommendation_ids(client):
    data = client.get("/api/setup/probe").json()
    assert data["probe"]["ram_gb"] == 32.0
    rec = data["recommendation"]
    assert set(rec) == {"intent", "plan", "reason"}
    assert set(rec["intent"]) == {"id", "label", "size_gb"}
    assert set(data["select"]) == {"provider", "model"}


def test_it_note_with_and_without_model(client):
    plain = client.get("/api/setup/notes/it")
    assert plain.status_code == 200
    assert "ollama" in plain.json()["text"].lower()
    rec = client.get("/api/setup/probe").json()["recommendation"]["intent"]
    named = client.get("/api/setup/notes/it", params={"model": rec["id"]})
    assert rec["id"] in named.json()["text"]
    assert client.get("/api/setup/notes/it", params={"model": "nope:1b"}).status_code == 404


def test_budget_note_errors(client):
    assert client.get("/api/setup/notes/budget", params={"provider": "nope", "model": "x"}).status_code == 404
    assert client.get("/api/setup/notes/budget", params={"provider": "anthropic", "model": "nope"}).status_code == 404
    local = client.get("/api/setup/notes/budget", params={"provider": "ollama", "model": "qwen3:8b"})
    assert (local.status_code, local.json()["detail"]) == (400, "budget notes are for cloud providers")


def test_budget_note_and_no_key_in_any_response(client, fake_keyring):
    fake_keyring.set_password("netstead", "anthropic", KEY)
    model = load_catalog()["anthropic"].default_model
    r = client.get("/api/setup/notes/budget", params={"provider": "anthropic", "model": model})
    assert r.status_code == 200
    bodies = [
        r.text,
        client.get("/api/setup/probe").text,
        client.get("/api/setup/state").text,
        client.get("/api/setup/notes/it").text,
    ]
    assert all(KEY not in text for text in bodies)
