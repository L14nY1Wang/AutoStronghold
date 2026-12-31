"""Lightweight screen-to-GameState parser designed for 6750 GRE (<200MB VRAM).

Combines fixed-resolution (1280x720) ROI crops, zero-shot icon feature retrieval
against PRTS static portraits, and RapidOCR for numeric counters.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from autostronghold.schema import GameState, KnowledgeBase


@dataclass(frozen=True)
class ROIRegion:
    """Normalized [0, 1] bounding box so coordinates scale cleanly if needed."""

    x: float
    y: float
    w: float
    h: float


class StateParser:
    """Parses a raw emulator screenshot into a structured GameState."""

    def __init__(
        self,
        kb: KnowledgeBase,
        roi_config: dict[str, ROIRegion] | None = None,
    ) -> None:
        self.kb = kb
        self.roi_config = roi_config or {}
        self._ocr: Any = None

    def _init_ocr(self) -> Any:
        if self._ocr is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
            except ImportError as exc:
                raise RuntimeError(
                    "RapidOCR is not installed. Run `uv sync --extra runtime`."
                ) from exc
            self._ocr = RapidOCR()
        return self._ocr

    def parse(self, frame: Any) -> GameState:
        """Convert a 1280x720 BGR/RGB frame into a GameState.

        ROI coordinates and icon embedding tables will be calibrated once the
        first batch of real Ubuntu Redroid screenshots is captured in Phase 0.
        """
        raise NotImplementedError(
            "Calibrate ROI boxes and portrait embeddings from real 1280x720 captures first."
        )
