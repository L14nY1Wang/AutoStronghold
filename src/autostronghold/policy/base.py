"""Base policy interface shared by Heuristic, Neural PPO, and MCTS agents."""

from __future__ import annotations

from abc import ABC, abstractmethod

from autostronghold.schema import GameState, SemanticAction


class BasePolicy(ABC):
    """Unified decision policy interface."""

    @abstractmethod
    def select_action(
        self,
        state: GameState,
        legal_actions: list[SemanticAction],
    ) -> SemanticAction:
        """Choose one legal SemanticAction given the current structured state."""

    def on_episode_start(self) -> None:
        """Reset any per-match internal policy memory."""
