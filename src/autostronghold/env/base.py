"""Unified environment interface shared by real emulator runs and offline simulator."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from autostronghold.schema import GameState, SemanticAction


class BattleOutcome(BaseModel):
    """Observed or predicted outcome of one automated combat wave."""

    round_num: int
    hp_before: int
    hp_after: int
    perfect_clear: bool = True
    boss_id: str | None = None
    hidden_core_active: bool = False
    uncertainty: float = 0.0  # Non-zero when estimated by Neural Combat Ensemble

    @property
    def hp_lost(self) -> int:
        return max(0, self.hp_before - self.hp_after)


class StepResult(BaseModel):
    """Standard transition tuple returned by StrongholdEnv.step()."""

    state: GameState
    reward: float = 0.0
    terminated: bool = False
    truncated: bool = False
    battle_outcome: BattleOutcome | None = None
    info: dict[str, Any] = Field(default_factory=dict)


class StrongholdEnv(ABC):
    """Abstract interface implemented by both LiveEmulatorEnv and OfflinePrepSimulator."""

    @abstractmethod
    def reset(self, mode_id: str = "mode_single_1", seed: int | None = None) -> GameState:
        """Start a new match and return the initial structured GameState."""

    @abstractmethod
    def step(self, action: SemanticAction) -> StepResult:
        """Execute one semantic action and return the next GameState & feedback."""

    def close(self) -> None:
        """Release emulator handles or resources."""
