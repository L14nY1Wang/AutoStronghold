"""Semantic action space and legal action enumeration / masking."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel

from .state import Direction, GamePhase, GameState, TileType


class ActionType(str, Enum):
    """High-level semantic actions translated by MaaActionExecutor or Simulator."""

    BUY_OPERATOR = "BUY_OPERATOR"
    BUY_EQUIP = "BUY_EQUIP"
    REFRESH_SHOP = "REFRESH_SHOP"
    UPGRADE_SHOP = "UPGRADE_SHOP"
    TOGGLE_FREEZE = "TOGGLE_FREEZE"
    SELL_UNIT = "SELL_UNIT"
    SELL_EQUIP = "SELL_EQUIP"
    DEPLOY_OR_MOVE = "DEPLOY_OR_MOVE"
    RETREAT_UNIT = "RETREAT_UNIT"
    EQUIP_ITEM = "EQUIP_ITEM"
    USE_STRATEGY_CMD = "USE_STRATEGY_CMD"
    PICK_OPTION = "PICK_OPTION"
    END_PREP = "END_PREP"


class SemanticAction(BaseModel):
    """A single structured action emitted by any policy."""

    action_type: ActionType
    slot_idx: int | None = None
    unit_uid: str | None = None
    equip_uid: str | None = None
    tile_id: str | None = None
    direction: Direction | None = None
    option_idx: int | None = None

    def short_repr(self) -> str:
        parts = [self.action_type.value]
        for key in ("slot_idx", "unit_uid", "equip_uid", "tile_id", "direction", "option_idx"):
            val = getattr(self, key)
            if val is not None:
                parts.append(f"{key}={val.value if isinstance(val, Enum) else val}")
        return "(" + ", ".join(parts) + ")"


def _can_place_on_tile(is_ranged: bool, tile_type: TileType) -> bool:
    """Stronghold Protocol rule: ranged operators may also deploy on melee tiles."""
    if tile_type in (TileType.UNDEPLOYABLE, TileType.BARRICADE):
        return False
    if is_ranged:
        return tile_type in (TileType.RANGED, TileType.MELEE, TileType.HIGH_GROUND_DEVICE)
    return tile_type == TileType.MELEE


def enumerate_legal_actions(state: GameState) -> list[SemanticAction]:
    """Generate the exact set of legal actions for the current GameState.

    Both the Heuristic baseline and Masked RL policies sample strictly from this
    set (or mask logits to match it), eliminating invalid exploration.
    """
    gs = state.global_state

    if gs.phase in (GamePhase.STRATEGY_PICK, GamePhase.TRIPLE_REWARD, GamePhase.CRISIS_CHOICE):
        return [
            SemanticAction(action_type=ActionType.PICK_OPTION, option_idx=opt.option_idx)
            for opt in state.pending_options
        ]

    if gs.phase != GamePhase.PREP:
        return []

    actions: list[SemanticAction] = []

    # 1. Shop recruitment (allow purchase if bench has space, or if it triggers a 3-of-a-kind merge)
    same_chess_counts: dict[str, int] = {}
    for unit in (*state.bench, *state.board_units):
        if not unit.is_golden and not unit.is_summon:
            same_chess_counts[unit.chess_id] = same_chess_counts.get(unit.chess_id, 0) + 1

    bench_has_space = len(state.bench) < gs.max_bench_size
    for slot in state.shop_operators:
        if slot.purchased or gs.gold < slot.price:
            continue
        would_triple = same_chess_counts.get(slot.chess_id, 0) >= 2
        if bench_has_space or would_triple:
            actions.append(
                SemanticAction(action_type=ActionType.BUY_OPERATOR, slot_idx=slot.slot_idx)
            )

    # 2. Equipment purchase
    if len(state.inventory) < gs.max_equip_inventory:
        for eslot in state.shop_equips:
            if not eslot.purchased and gs.gold >= eslot.price:
                actions.append(
                    SemanticAction(action_type=ActionType.BUY_EQUIP, slot_idx=eslot.slot_idx)
                )

    # 3. Shop refresh & upgrade
    if gs.gold >= gs.shop_refresh_cost:
        actions.append(SemanticAction(action_type=ActionType.REFRESH_SHOP))
    if gs.shop_level < gs.max_shop_level and gs.gold >= gs.shop_upgrade_cost:
        actions.append(SemanticAction(action_type=ActionType.UPGRADE_SHOP))

    # 4. Deploy from bench onto open compatible tiles
    empty_tiles = [t for t in state.board_tiles if t.occupant_uid is None]
    if state.deployed_count() < gs.deploy_limit:
        for unit in state.bench:
            for tile in empty_tiles:
                if _can_place_on_tile(unit.is_ranged, tile.tile_type):
                    for direction in Direction:
                        actions.append(
                            SemanticAction(
                                action_type=ActionType.DEPLOY_OR_MOVE,
                                unit_uid=unit.uid,
                                tile_id=tile.tile_id,
                                direction=direction,
                            )
                        )

    # 5. Reposition / retreat board units & sell owned units
    for unit in state.board_units:
        if not unit.is_summon:
            if bench_has_space:
                actions.append(SemanticAction(action_type=ActionType.RETREAT_UNIT, unit_uid=unit.uid))
            actions.append(SemanticAction(action_type=ActionType.SELL_UNIT, unit_uid=unit.uid))
        for tile in empty_tiles:
            if _can_place_on_tile(unit.is_ranged, tile.tile_type):
                for direction in Direction:
                    actions.append(
                        SemanticAction(
                            action_type=ActionType.DEPLOY_OR_MOVE,
                            unit_uid=unit.uid,
                            tile_id=tile.tile_id,
                            direction=direction,
                        )
                    )

    for unit in state.bench:
        if not unit.is_summon:
            actions.append(SemanticAction(action_type=ActionType.SELL_UNIT, unit_uid=unit.uid))

    # 6. Equip items onto units with free slots
    for item in state.inventory:
        actions.append(SemanticAction(action_type=ActionType.SELL_EQUIP, equip_uid=item.uid))
        for unit in (*state.board_units, *state.bench):
            if not unit.is_summon and len(unit.equips) < unit.equip_slot_num:
                actions.append(
                    SemanticAction(
                        action_type=ActionType.EQUIP_ITEM,
                        equip_uid=item.uid,
                        unit_uid=unit.uid,
                    )
                )

    # 7. Active strategy command
    if gs.strategy_cmd_ready:
        actions.append(SemanticAction(action_type=ActionType.USE_STRATEGY_CMD))

    # 8. End preparation phase
    actions.append(SemanticAction(action_type=ActionType.END_PREP))
    return actions
