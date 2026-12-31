"""ADB screenshot & touch execution wrapper built on MaaXYZ/MaaFramework.

Reuses MaaFramework (`maafw`) instead of reimplementing ADB/minitouch/minicap protocols.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class MaaControllerConfig:
    adb_path: str = "adb"
    address: str = "127.0.0.1:5555"
    resolution: tuple[int, int] = (1280, 720)
    action_delay_ms: int = 120


class MaaEmulatorController:
    """Thin wrapper around `maa.controller.AdbController` for Stronghold Protocol gestures."""

    def __init__(self, config: MaaControllerConfig) -> None:
        self.config = config
        self._controller: Any = None

    def connect(self) -> None:
        """Connect to the Ubuntu Redroid/Waydroid instance via MaaFramework."""
        try:
            from maa.controller import AdbController
        except ImportError as exc:
            raise RuntimeError(
                "MaaFramework (`maafw`) is not installed. Run `uv sync --extra runtime` on the runtime host."
            ) from exc

        self._controller = AdbController(
            adb_path=self.config.adb_path,
            address=self.config.address,
        )
        job = self._controller.post_connection()
        job.wait()
        if not self._controller.connected:
            raise ConnectionError(f"Failed to connect to ADB device {self.config.address}")

    def screencap(self) -> Any:
        """Capture an RGB/BGR frame via MaaFramework's fast screencap pipeline."""
        self._ensure_connected()
        job = self._controller.post_screencap()
        job.wait()
        return self._controller.cached_image

    def click(self, x: int, y: int) -> None:
        self._ensure_connected()
        self._controller.post_click(x, y).wait()

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 350) -> None:
        """Drag operator/equipment or pull facing direction."""
        self._ensure_connected()
        self._controller.post_swipe(x1, y1, x2, y2, duration_ms).wait()

    def deploy_with_direction(
        self,
        src_xy: tuple[int, int],
        tile_xy: tuple[int, int],
        dir_offset_xy: tuple[int, int],
    ) -> None:
        """Composite Stronghold gesture: drag unit to tile, then swipe to set facing."""
        self.swipe(src_xy[0], src_xy[1], tile_xy[0], tile_xy[1], duration_ms=400)
        self.swipe(
            tile_xy[0],
            tile_xy[1],
            tile_xy[0] + dir_offset_xy[0],
            tile_xy[1] + dir_offset_xy[1],
            duration_ms=250,
        )

    def _ensure_connected(self) -> None:
        if self._controller is None:
            raise RuntimeError("Controller is not connected. Call connect() first.")
