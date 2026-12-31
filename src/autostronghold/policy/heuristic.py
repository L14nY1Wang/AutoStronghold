"""Phase 1 lightweight heuristic baseline for zero-data bootstrap sampling.

Prioritizes:
1. Deploying bench units up to deploy_limit (respecting tile compatibility)
2. Completing 3-of-a-kind golden merges and stacking active core bonds
3. Equipping idle items onto highest-tier board carries
4. Pacing shop upgrades and controlled refreshes with epsilon exploration
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from autostronghold.schema import (
    ActionType,
    Direction,
    GameState,
    KnowledgeBase,
    SemanticAction,
)

from .base import BasePolicy


@dataclass
class HeuristicConfig:
    exploration_eps: float = 0.10
    max_refresh_per_round: int = 4
    seed: int | None = None


class HeuristicPolicy(BasePolicy):
    """Rule-based baseline policy with controlled exploration for collecting diverse war logs."""

    def __init__(self, kb: KnowledgeBase, config: HeuristicConfig | None = None) -> None:
        self.kb = kb
        self.config = config or HeuristicConfig()
        self._rng = random.Random(self.config.seed)
        self._refreshes_this_round = 0
        self._last_round = -1

    def on_episode_start(self) -> None:
        self._refreshes_this_round = 0
        self._last_round = -1

    def select_action(
        self,
        state: GameState,
        legal_actions: list[SemanticAction],
    ) -> SemanticAction:
        if not legal_actions:
            raise ValueError("legal_actions must be non-empty")

        gs = state.global_state
        if gs.round_num != self._last_round:
            self._last_round = gs.round_num
            self._refreshes_this_round = 0

        # Non-prep modal choices (strategy pick / triple reward / crisis)
        pick_actions = [a for a in legal_actions if a.action_type == ActionType.PICK_OPTION]
        if pick_actions:
            return self._rng.choice(pick_actions)

        # Mild epsilon exploration over constructive actions to diversify battle data
        if self._rng.random() < self.config.exploration_eps:
            constructive = [
                a for a in legal_actions
                if a.action_type in (ActionType.BUY_OPERATOR, ActionType.UPGRADE_SHOP, ActionType.REFRESH_SHOP)
            ]
            if constructive:
                chosen = self._rng.choice(constructive)
                if chosen.action_type == ActionType.REFRESH_SHOP:
                    self._refreshes_this_round += 1
                return chosen

        # 1. Deploy highest-tier bench units if deploy slots remain
        if state.deployed_count() < gs.deploy_limit and state.bench:
            bench_uids = {u.uid for u in state.bench}
            deploy_actions = [
                a for a in legal_actions
                if a.action_type == ActionType.DEPLOY_OR_MOVE and a.unit_uid in bench_uids
            ]
            if deploy_actions:
                return max(
                    deploy_actions,
                    key=lambda a: self._score_deploy(state, a),
                )

        # 2. Equip idle inventory items onto strongest deployed operator
        equip_actions = [a for a in legal_actions if a.action_type == ActionType.EQUIP_ITEM]
        if equip_actions:
            return max(equip_actions, key=lambda a: self._score_equip(state, a))

        # 3. Buy high-value operators (triples > active bond > highest tier)
        buy_actions = [a for a in legal_actions if a.action_type == ActionType.BUY_OPERATOR]
        if buy_actions:
            best_buy = max(buy_actions, key=lambda a: self._score_buy(state, a))
            if self._score_buy(state, best_buy) >= 2.0:
                return best_buy

        # 4. Upgrade shop when affordable and board is reasonably populated
        upgrade = next((a for a in legal_actions if a.action_type == ActionType.UPGRADE_SHOP), None)
        if upgrade is not None and (state.deployed_count() >= min(4, gs.round_num + 1)):
            return upgrade

        # 5. Controlled refresh when holding excess gold
        refresh = next((a for a in legal_actions if a.action_type == ActionType.REFRESH_SHOP), None)
        if (
            refresh is not None
            and gs.gold >= 3
            and self._refreshes_this_round < self.config.max_refresh_per_round
        ):
            self._refreshes_this_round += 1
            return refresh

        # 6. End preparation phase
        end_prep = next((a for a in legal_actions if a.action_type == ActionType.END_PREP), None)
        return end_prep or legal_actions[0]

    def _score_buy(self, state: GameState, action: SemanticAction) -> float:
        slot = next((s for s in state.shop_operators if s.slot_idx == action.slot_idx), None)
        if slot is None:
            return -1.0
        owned_same = sum(
            1 for u in (*state.board_units, *state.bench)
            if u.chess_id == slot.chess_id and not u.is_golden
        )
        score = float(slot.tier)
        if owned_same == 2:
            score += 8.0  # Immediate golden triple
        elif owned_same == 1:
            score += 2.0  # Pair potential

        # Synergy contribution
        for bid in slot.bond_ids:
            syn = state.synergies.get(bid)
            if syn is not None:
                score += 2.5 if syn.is_active else 1.5
        return score

    def _score_deploy(self, state: GameState, action: SemanticAction) -> float:
        unit = state.unit_by_uid(action.unit_uid or "")
        if unit is None:
            return -1.0
        score = unit.tier * 2.0 + (3.0 if unit.is_golden else 0.0)
        # Prefer default RIGHT/LEFT facing toward incoming lanes before map calibration
        if action.direction in (Direction.RIGHT, Direction.LEFT):
            score += 0.2
        return score

    def _score_equip(self, state: GameState, action: SemanticAction) -> float:
        unit = state.unit_by_uid(action.unit_uid or "")
        if unit is None or unit.tile_id is None:
            return -1.0
        return unit.tier * 2.0 + (4.0 if unit.is_golden else 0.0)
