"""Offline hybrid simulator: deterministic prep rules + pluggable CombatEvaluator.

Used in Phase 2/3 on the RTX PRO 6000 for 10,000x faster Maskable PPO / MCTS training.
"""

from __future__ import annotations

import random

from autostronghold.combat_model.ensemble import CombatEvaluator, DummyCombatEvaluator
from autostronghold.schema import (
    ActionType,
    BoardTile,
    GamePhase,
    GameState,
    GlobalState,
    KnowledgeBase,
    OperatorInstance,
    SemanticAction,
    ShopOperatorSlot,
    SynergyState,
    TileType,
)

from .base import BattleOutcome, StepResult, StrongholdEnv


class OfflinePrepSimulator(StrongholdEnv):
    """Lightweight deterministic prep-phase simulator driven by PRTS KnowledgeBase."""

    def __init__(
        self,
        kb: KnowledgeBase,
        combat_evaluator: CombatEvaluator | None = None,
        uncertainty_penalty: float = 0.5,
        max_rounds: int = 12,
    ) -> None:
        self.kb = kb
        self.combat_evaluator = combat_evaluator or DummyCombatEvaluator()
        self.uncertainty_penalty = uncertainty_penalty
        self.max_rounds = max_rounds
        self._rng = random.Random()
        self._uid_seq = 0
        self._state = GameState()

    def _next_uid(self, prefix: str) -> str:
        self._uid_seq += 1
        return f"{prefix}_{self._uid_seq}"

    def reset(self, mode_id: str = "mode_single_1", seed: int | None = None) -> GameState:
        self._rng = random.Random(seed)
        self._uid_seq = 0
        consts = self.kb.constants
        mode = self.kb.modes.get(mode_id)
        shop_lv1 = mode.shop_levels.get(1, {}) if mode else {}

        # Default 4x4 tactical grid placeholder until map-specific topologies are loaded
        tiles = [
            BoardTile(
                tile_id=f"r{r}_c{c}",
                row=r,
                col=c,
                tile_type=TileType.RANGED if r in (0, 3) else TileType.MELEE,
            )
            for r in range(4)
            for c in range(4)
        ]

        self._state = GameState(
            global_state=GlobalState(
                mode_id=mode_id,
                is_multiplayer=(mode.mode_type == "MULTI") if mode else False,
                round_num=1,
                phase=GamePhase.PREP,
                hp=25,
                max_hp=25,
                gold=4,
                shop_level=1,
                max_shop_level=int(consts.get("storeCntMax", 6)),
                shop_upgrade_cost=int(shop_lv1.get("initialUpgradePrice", 1)),
                shop_refresh_cost=int(consts.get("shopRefreshPrice", 1)),
                deploy_limit=int(consts.get("maxBattleChessCnt", 8)),
                max_bench_size=int(consts.get("maxDeckChessCnt", 10)),
                max_equip_inventory=int(consts.get("maxDeckEquipmentChessCnt", 5)),
            ),
            board_tiles=tiles,
        )
        self._roll_shop()
        self._recompute_synergies()
        return self._state.model_copy(deep=True)

    def step(self, action: SemanticAction) -> StepResult:
        gs = self._state.global_state
        reward = 0.0
        terminated = False
        battle_outcome: BattleOutcome | None = None

        if action.action_type == ActionType.BUY_OPERATOR and action.slot_idx is not None:
            self._handle_buy_operator(action.slot_idx)
        elif action.action_type == ActionType.REFRESH_SHOP:
            if gs.gold >= gs.shop_refresh_cost:
                gs.gold -= gs.shop_refresh_cost
                self._roll_shop()
        elif action.action_type == ActionType.UPGRADE_SHOP:
            if gs.shop_level < gs.max_shop_level and gs.gold >= gs.shop_upgrade_cost:
                gs.gold -= gs.shop_upgrade_cost
                gs.shop_level += 1
                gs.shop_upgrade_cost = self._upgrade_cost_for(gs.mode_id, gs.shop_level)
        elif action.action_type == ActionType.DEPLOY_OR_MOVE:
            self._handle_deploy_or_move(action)
        elif action.action_type == ActionType.RETREAT_UNIT and action.unit_uid is not None:
            self._handle_retreat(action.unit_uid)
        elif action.action_type == ActionType.SELL_UNIT and action.unit_uid is not None:
            self._handle_sell_unit(action.unit_uid)
        elif action.action_type == ActionType.END_PREP:
            battle_outcome = self.combat_evaluator.evaluate(self._state)
            gs.hp = max(0, gs.hp - battle_outcome.hp_lost)
            # Conservative Dyna-RL reward shaping: penalize HP loss and model uncertainty
            reward = (1.0 if battle_outcome.perfect_clear else -0.25 * battle_outcome.hp_lost)
            reward -= self.uncertainty_penalty * battle_outcome.uncertainty
            if gs.hp <= 0 or gs.round_num >= self.max_rounds:
                gs.phase = GamePhase.GAME_OVER
                terminated = True
                if gs.hp > 0:
                    reward += 5.0
            else:
                gs.round_num += 1
                gs.gold += min(10, 4 + gs.round_num // 2)
                gs.shop_upgrade_cost = max(0, gs.shop_upgrade_cost - 1)
                self._roll_shop()

        self._recompute_synergies()
        return StepResult(
            state=self._state.model_copy(deep=True),
            reward=reward,
            terminated=terminated,
            battle_outcome=battle_outcome,
        )

    def _upgrade_cost_for(self, mode_id: str, shop_level: int) -> int:
        mode = self.kb.modes.get(mode_id)
        if mode and shop_level in mode.shop_levels:
            return int(mode.shop_levels[shop_level].get("initialUpgradePrice", 4))
        return max(1, shop_level * 2)

    def _roll_shop(self) -> None:
        gs = self._state.global_state
        mode = self.kb.modes.get(gs.mode_id)
        slot_count = 4
        if mode and gs.shop_level in mode.shop_levels:
            slot_count = int(mode.shop_levels[gs.shop_level].get("charChessCount", 4))

        eligible = [
            op for op in self.kb.operators.values()
            if not op.is_hidden and op.tier <= gs.shop_level
        ]
        if not eligible:
            self._state.shop_operators = []
            return

        slots: list[ShopOperatorSlot] = []
        for idx in range(slot_count):
            op = self._rng.choice(eligible)
            slots.append(
                ShopOperatorSlot(
                    slot_idx=idx,
                    chess_id=op.chess_id,
                    char_id=op.char_id,
                    tier=op.tier,
                    price=op.purchase_price,
                    bond_ids=list(op.bond_ids),
                )
            )
        self._state.shop_operators = slots

    def _handle_buy_operator(self, slot_idx: int) -> None:
        gs = self._state.global_state
        slot = next((s for s in self._state.shop_operators if s.slot_idx == slot_idx), None)
        if slot is None or slot.purchased or gs.gold < slot.price:
            return
        op = self.kb.operators.get(slot.chess_id)
        if op is None:
            return
        gs.gold -= slot.price
        slot.purchased = True
        unit = OperatorInstance(
            uid=self._next_uid("u"),
            chess_id=op.chess_id,
            char_id=op.char_id,
            tier=op.tier,
            sell_price=op.sell_price,
            bond_ids=list(op.bond_ids),
            equip_slot_num=op.equip_slot_num,
            is_ranged=(op.position == "RANGED"),
        )
        self._state.bench.append(unit)
        self._try_triple_merge(op.chess_id)

    def _try_triple_merge(self, chess_id: str) -> None:
        matches = [
            u for u in (*self._state.board_units, *self._state.bench)
            if u.chess_id == chess_id and not u.is_golden and not u.is_summon
        ]
        if len(matches) < 3:
            return
        keeper = matches[0]
        keeper.is_golden = True
        for extra in matches[1:3]:
            self._remove_unit(extra.uid)

    def _handle_deploy_or_move(self, action: SemanticAction) -> None:
        if not action.unit_uid or not action.tile_id:
            return
        tile = self._state.tile_by_id(action.tile_id)
        if tile is None or tile.occupant_uid is not None:
            return
        unit = self._state.unit_by_uid(action.unit_uid)
        if unit is None:
            return
        if unit.tile_id is not None:
            old_tile = self._state.tile_by_id(unit.tile_id)
            if old_tile:
                old_tile.occupant_uid = None
        else:
            if self._state.deployed_count() >= self._state.global_state.deploy_limit:
                return
            self._state.bench = [u for u in self._state.bench if u.uid != unit.uid]
            self._state.board_units.append(unit)
        unit.tile_id = tile.tile_id
        unit.direction = action.direction
        tile.occupant_uid = unit.uid

    def _handle_retreat(self, unit_uid: str) -> None:
        unit = next((u for u in self._state.board_units if u.uid == unit_uid), None)
        if unit is None or len(self._state.bench) >= self._state.global_state.max_bench_size:
            return
        if unit.tile_id:
            tile = self._state.tile_by_id(unit.tile_id)
            if tile:
                tile.occupant_uid = None
        unit.tile_id = None
        unit.direction = None
        self._state.board_units = [u for u in self._state.board_units if u.uid != unit_uid]
        self._state.bench.append(unit)

    def _handle_sell_unit(self, unit_uid: str) -> None:
        unit = self._state.unit_by_uid(unit_uid)
        if unit is None:
            return
        self._state.global_state.gold += unit.sell_price
        self._remove_unit(unit_uid)

    def _remove_unit(self, unit_uid: str) -> None:
        for u in self._state.board_units:
            if u.uid == unit_uid and u.tile_id:
                tile = self._state.tile_by_id(u.tile_id)
                if tile:
                    tile.occupant_uid = None
        self._state.board_units = [u for u in self._state.board_units if u.uid != unit_uid]
        self._state.bench = [u for u in self._state.bench if u.uid != unit_uid]

    def _recompute_synergies(self) -> None:
        bond_chars: dict[str, set[str]] = {}
        for unit in self._state.board_units:
            for bid in (*unit.bond_ids, *unit.extra_bond_ids):
                bond_chars.setdefault(bid, set()).add(unit.char_id)
        synergies: dict[str, SynergyState] = {}
        for bid, chars in bond_chars.items():
            meta = self.kb.bonds.get(bid)
            threshold = meta.active_count if meta else 3
            prev = self._state.synergies.get(bid)
            synergies[bid] = SynergyState(
                bond_id=bid,
                unique_board_count=len(chars),
                active_threshold=threshold,
                is_active=len(chars) >= threshold,
                fixed_stacks=prev.fixed_stacks if prev else 0,
                temp_stacks=prev.temp_stacks if prev else 0,
            )
        self._state.synergies = synergies
