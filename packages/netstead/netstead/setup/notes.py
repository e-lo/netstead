"""Plain-text notes the user can send: one asks IT to install Ollama, one asks a manager to approve an API key.

Filled from this machine's probe and the model catalog. Never contains an API key.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from string import Template
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from netstead.config import AssistantSettings
    from netstead.llm.catalog import ModelInfo, ProviderInfo
    from netstead.setup.probe import Probe

__all__ = ["Usage", "budget_note", "it_note", "monthly_estimate"]

_DOWNLOADS = {
    "darwin": ("macOS", "https://ollama.com/download/mac"),
    "windows": ("Windows", "https://ollama.com/download/windows"),
    "linux": ("Linux", "https://ollama.com/download/linux"),
}
_UNINSTALL = {
    "darwin": "  Quit Ollama, then delete Ollama from the Applications folder.\n"
    "  Downloaded models can be removed by deleting the folder ~/.ollama.",
    "windows": "  Open Settings, then Apps, choose Ollama and select Uninstall.\n"
    "  Downloaded models can be removed by deleting the folder .ollama in the user profile.",
    "linux": "  Stop the service and delete the ollama binary; the install page lists the steps.\n"
    "  Downloaded models can be removed by deleting the .ollama folder.",
}
_NO_ESTIMATE = "no estimate: prices for this model are not in netstead's catalog"


@dataclass(frozen=True)
class Usage:
    """Typical use, stated so a reader can adjust the estimate."""

    requests_per_day: int = 40
    input_tokens: int = 3000
    output_tokens: int = 300
    workdays_per_month: int = 21


def monthly_estimate(model: ModelInfo, usage: Usage) -> float | None:
    """Estimated USD per month, or ``None`` when the catalog lacks a price for ``model``."""
    if model.price_in_per_mtok is None or model.price_out_per_mtok is None:
        return None
    per_request = usage.input_tokens * model.price_in_per_mtok + usage.output_tokens * model.price_out_per_mtok
    return usage.requests_per_day * usage.workdays_per_month * per_request / 1e6


def _template(name: str) -> Template:
    return Template((resources.files("netstead.setup") / "templates" / name).read_text(encoding="utf-8"))


def it_note(probe: Probe, model: ModelInfo | None) -> str:
    """The note asking IT to install Ollama on this machine."""
    os_label, url = _DOWNLOADS.get(probe.os, (probe.os or "this operating system", "https://ollama.com/download"))
    if model is None:
        disk = "  No model is recommended for this machine yet."
    elif model.size_gb is None:
        disk = f"  The recommended model is {model.label} ({model.id}); its download size is not listed."
    else:
        disk = f"  About {model.size_gb:g} GB for the recommended model, {model.label} ({model.id})."
    machine = f"{os_label}, {probe.arch}"
    if probe.ram_gb is not None:
        machine += f", {probe.ram_gb:g} GB memory"
    return _template("it_note.txt").substitute(
        os_label=os_label,
        download_url=url,
        disk_line=disk,
        uninstall_line=_UNINSTALL.get(probe.os, _UNINSTALL["linux"]),
        machine_line=machine,
    )


def budget_note(
    provider: ProviderInfo,
    model: ModelInfo,
    usage: Usage,
    assistant: AssistantSettings,
    sends: list[str],
) -> str:
    """The note asking a manager to approve an API key; ``sends`` is ``registry.disclosure(provider)``."""
    estimate = monthly_estimate(model, usage)
    estimate_line = _NO_ESTIMATE if estimate is None else f"About ${estimate:.2f} a month."
    prices_line = f"Prices as of {provider.prices_checked}." if provider.prices_checked else ""
    cap = assistant.monthly_cap_usd
    return _template("budget_note.txt").substitute(
        provider_label=provider.label,
        model_label=model.label,
        model_id=model.id,
        estimate_line=estimate_line,
        prices_line=prices_line,
        requests_per_day=usage.requests_per_day,
        workdays_per_month=usage.workdays_per_month,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_guard=f"{assistant.cost_guard_usd:.2f}",
        monthly_line="no monthly cap set." if cap is None else f"netstead stops at ${cap:.2f} a month.",
        sends_lines="\n".join(f"  - {item}" for item in sends),
    )
