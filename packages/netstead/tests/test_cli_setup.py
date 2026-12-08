"""``netstead setup`` and doctor's AI readiness rows: the probe is faked, nothing touches the network."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from netstead.cli.app import app
from netstead.setup import probe as P
from netstead.setup.state import load_state
from typer.testing import CliRunner

runner = CliRunner()

DOWN = P.OllamaState(installed=False, running=False, models=(), base_url="http://localhost:11434", error="refused")


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("NETSTEAD_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(P, "ram_gb", lambda: 16.0)
    monkeypatch.setattr(P, "gpu", lambda: (None, None))
    monkeypatch.setattr(P, "ollama_installed", lambda: False)
    monkeypatch.setattr(P, "container_kind", lambda root=Path("/"): None)
    monkeypatch.setattr(P, "_ollama_state", lambda registry: DOWN)
    return tmp_path


def config_text(tmp_path: Path) -> str:
    path = tmp_path / "config.toml"
    return path.read_text() if path.exists() else ""


def test_it_note_prints_the_note() -> None:
    result = runner.invoke(app, ["setup", "--it-note"])
    assert result.exit_code == 0, result.output
    assert "Ollama" in result.stdout


def test_json_prints_probe_and_recommendation() -> None:
    result = runner.invoke(app, ["setup", "--json"])
    assert result.exit_code == 0, result.output
    body = json.loads(result.stdout)
    assert body["probe"]["ollama"]["running"] is False
    assert body["recommendation"]["intent"]["id"] == "qwen3:4b"


def test_all_enter_writes_only_state(isolated: Path) -> None:
    result = runner.invoke(app, ["setup"], input="\n\n\n\n")
    assert result.exit_code == 0, result.output
    assert config_text(isolated) == ""
    state = load_state()
    assert state is not None and state.setup == "done"


def test_changed_answers_are_written(isolated: Path) -> None:
    result = runner.invoke(app, ["setup"], input="1\n/data/nets, /more\ncsv\n\n")
    assert result.exit_code == 0, result.output
    text = config_text(isolated)
    assert "allow_remote = false" in text
    assert "/data/nets" in text and "/more" in text
    assert 'default_format = "csv"' in text


def test_third_answer_turns_project_notes_on(isolated: Path) -> None:
    result = runner.invoke(app, ["setup"], input="3\n\n\n\n")
    assert result.exit_code == 0, result.output
    assert 'project_context = "on"' in config_text(isolated)


def test_cloud_provider_asks_spending_and_names_set_key(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NETSTEAD_SELECT__PROVIDER", "anthropic")
    for var in ("ANTHROPIC_API_KEY", "NETSTEAD_ANTHROPIC_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr("netstead.llm.secrets.SecretStore.lookup", lambda self, slot: None)
    result = runner.invoke(app, ["setup"], input="\n2.5\n30\n\n\n\n")
    assert result.exit_code == 0, result.output
    assert "netstead llm set-key anthropic" in result.stdout
    text = config_text(isolated)
    assert "cost_guard_usd = 2.5" in text and "monthly_cap_usd = 30" in text


@pytest.fixture
def cloud_selected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NETSTEAD_SELECT__PROVIDER", "anthropic")
    monkeypatch.setattr("netstead.llm.secrets.SecretStore.lookup", lambda self, slot: None)


def test_monthly_cap_blank_keeps_it_and_none_removes_it(isolated: Path, cloud_selected: None) -> None:
    (isolated / "config.toml").write_text("[assistant]\nmonthly_cap_usd = 30.0\n")
    result = runner.invoke(app, ["setup"], input="\n\n\n\n\n\n")
    assert result.exit_code == 0, result.output
    assert "Monthly cap ('none' to remove)" in result.stdout and "blank for none" not in result.stdout
    assert "monthly_cap_usd = 30" in config_text(isolated)
    result = runner.invoke(app, ["setup"], input="\n\nnone\n\n\n\n")
    assert result.exit_code == 0, result.output
    assert "monthly_cap_usd" not in config_text(isolated)


def test_cost_guard_asks_again_for_none(isolated: Path, cloud_selected: None) -> None:
    result = runner.invoke(app, ["setup"], input="\nnone\n3\n\n\n\n\n")
    assert result.exit_code == 0, result.output
    assert "enter a dollar amount of 0 or more\n" in result.stdout
    assert "cost_guard_usd = 3" in config_text(isolated)


def test_budget_note_needs_provider_and_model() -> None:
    result = runner.invoke(app, ["setup", "--budget-note"])
    assert result.exit_code == 2
    assert "--provider" in result.output


def test_budget_note_unknown_provider_exits_1() -> None:
    result = runner.invoke(app, ["setup", "--budget-note", "--provider", "nope", "--model", "x"])
    assert result.exit_code == 1


def test_budget_note_prints() -> None:
    result = runner.invoke(app, ["setup", "--budget-note", "--provider", "anthropic", "--model", "claude-haiku-5-5"])
    assert result.exit_code == 0, result.output
    assert "Anthropic" in result.stdout


def test_doctor_reports_ai_rows_and_still_passes() -> None:
    result = runner.invoke(app, ["doctor", "--json"])
    assert result.exit_code == 0, result.output
    rows: list[dict[str, Any]] = json.loads(result.stdout)
    ai = [r for r in rows if r["name"].startswith("ai_")]
    assert [r["name"] for r in ai] == [
        "ai_ollama_installed",
        "ai_ollama_running",
        "ai_model_present",
        "ai_key_configured",
        "ai_keyring",
    ]
    assert all(r["ok"] for r in ai)
    assert "not installed" in ai[0]["detail"]
