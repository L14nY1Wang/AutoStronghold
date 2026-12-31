"""Neural Combat Evaluator Ensemble interface for Conservative Dyna Sim2Real RL."""

from __future__ import annotations

from abc import ABC, abstractmethod

from autostronghold.env.base import BattleOutcome
from autostronghold.schema import GameState


class CombatEvaluator(ABC):
    """Predicts wave outcome (HP loss distribution + epistemic uncertainty) for a board."""

    @abstractmethod
    def evaluate(self, state: GameState) -> BattleOutcome:
        """Estimate combat outcome from deployed units, facing, equips, synergies, and wave."""


class DummyCombatEvaluator(CombatEvaluator):
    """Simple analytic placeholder used only for unit tests before Phase 2 combat data arrives."""

    def evaluate(self, state: GameState) -> BattleOutcome:
        gs = state.global_state
        power = sum(
            u.tier * (2.2 if u.is_golden else 1.0) + 0.5 * len(u.equips)
            for u in state.board_units
        )
        power += sum(2.5 for s in state.synergies.values() if s.is_active)
        required = 3.0 + gs.round_num * 2.2
        if power >= required:
            hp_lost = 0
        else:
            hp_lost = max(1, round((required - power) * 0.8))
        return BattleOutcome(
            round_num=gs.round_num,
            hp_before=gs.hp,
            hp_after=max(0, gs.hp - hp_lost),
            perfect_clear=(hp_lost == 0),
            boss_id=gs.next_wave_boss_id,
            hidden_core_active=gs.hidden_core_active,
            uncertainty=0.0,
        )
