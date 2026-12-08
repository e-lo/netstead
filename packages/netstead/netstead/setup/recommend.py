"""Pick the local models worth suggesting for this machine's memory and GPU."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from netstead.llm.catalog import Catalog, ModelInfo
from netstead.setup.probe import Probe

__all__ = ["TIERS", "Recommendation", "recommend"]

#: (min RAM GB, min VRAM GB or None, intent model id, plan model id), largest first. A machine meets a
#: tier when its RAM or its discrete-GPU VRAM reaches the minimum (``None``: no GPU path); the first
#: tier met wins.
TIERS: tuple[tuple[float, float | None, str | None, str | None], ...] = (
    (48, 24, "qwen3:14b", "qwen3:32b"),
    (24, 12, "qwen3:14b", None),
    (12, None, "qwen3:4b", None),
)

_PROVIDER = "ollama"


@dataclass(frozen=True)
class Recommendation:
    """The models to suggest for each job, and one sentence on why."""

    intent: ModelInfo | None
    plan: ModelInfo | None
    reason: str


def recommend(probe: Probe, catalog: Catalog) -> Recommendation:
    """Recommend an intent model and a plan model from RAM and VRAM, using only catalog entries."""
    if probe.ram_gb is None:
        return Recommendation(None, None, "Could not read this machine's memory, so no local model is suggested.")
    # Apple unified memory is the same pool as RAM: count it once, as RAM.
    vram = None if probe.gpu == "apple" else probe.gpu_vram_gb
    start = next(
        (
            i
            for i, (ram, gpu_ram, _, _) in enumerate(TIERS)
            if probe.ram_gb >= ram or (gpu_ram is not None and vram is not None and vram >= gpu_ram)
        ),
        None,
    )
    if start is None:
        return Recommendation(None, None, f"{probe.ram_gb:g} GB of memory is too little for a useful local model.")
    if _PROVIDER not in catalog.providers:
        return Recommendation(None, None, "The model catalog has no local (Ollama) provider, so no model is suggested.")
    intent = _first_in_catalog(catalog, (t[2] for t in TIERS[start:]))
    plan = _first_in_catalog(catalog, (t[3] for t in TIERS[start:]))
    # RAM is named when it alone reaches the tier; otherwise the GPU must have decided it.
    if probe.ram_gb >= TIERS[start][0]:
        reason = f"{probe.ram_gb:g} GB of memory fits these models."
    else:
        reason = f"{vram:g} GB of GPU memory fits these models."
    return Recommendation(intent, plan, reason)


def _first_in_catalog(catalog: Catalog, ids: Iterable[str | None]) -> ModelInfo | None:
    """The first id (largest first) that the catalog's Ollama entry has."""
    provider = catalog[_PROVIDER]
    for model_id in ids:
        if model_id and (found := provider.model(model_id)):
            return found
    return None
