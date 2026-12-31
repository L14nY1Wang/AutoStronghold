"""Unified structured state schema for Arknights: Stronghold Protocol.

Designed around official act3autochess/V3_1_1 constants and IDs, with first-class
extension hooks (`allies`) reserved for Phase 2 multiplayer co-op mode.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class GamePhase(str, Enum):
    """High-level phase of a Stronghold Protocol match."""

    STRATEGY_PICK = "STRATEGY_PICK"
    PREP = "PREP"
    TRIPLE_REWARD = "TRIPLE_REWARD"
    CRISIS_CHOICE = "CRISIS_CHOICE"
    BATTLE = "BATTLE"
    ROUND_SUMMARY = "ROUND_SUMMARY"
    GAME_OVER = "GAME_OVER"


class TileType(str, Enum):
    """Deployable tile category on the battlefield grid."""

    MELEE = "MELEE"
    RANGED = "RANGED"
    BARRICADE = "BARRICADE"
    HIGH_GROUND_DEVICE = "HIGH_GROUND_DEVICE"
    UNDEPLOYABLE = "UNDEPLOYABLE"


class Direction(str, Enum):
    """Operator facing direction on the tactical grid."""

    UP = "UP"
    DOWN = "DOWN"
    LEFT = "LEFT"
    RIGHT = "RIGHT"


class GlobalState(BaseModel):
    """Match-level economy, progression, and difficulty context."""

    mode_id: str = "mode_single_1"
    is_multiplayer: bool = False
    stage_id: str = ""
    round_num: int = 1
    phase: GamePhase = GamePhase.PREP
    hp: int = 25
    max_hp: int = 25
    gold: int = 0
    shop_level: int = 1
    max_shop_level: int = 6
    shop_upgrade_cost: int = 1
    shop_refresh_cost: int = 1
    shop_frozen: bool = False
    deploy_limit: int = 8
    max_bench_size: int = 10
    max_equip_inventory: int = 5
    band_id: str | None = None
    strategy_cmd_ready: bool = False
    hidden_core_unlocked: bool = False
    hidden_core_active: bool = False
    next_wave_boss_id: str | None = None
    prep_seconds_left: float | None = None


class ShopOperatorSlot(BaseModel):
    """A single recruitable operator card in the supply shop."""

    slot_idx: int
    chess_id: str
    char_id: str
    tier: int = Field(ge=1, le=6)
    price: int = 2
    bond_ids: list[str] = Field(default_factory=list)
    purchased: bool = False


class ShopEquipSlot(BaseModel):
    """A single purchasable equipment card in the supply shop."""

    slot_idx: int
    item_id: str
    tier: int = Field(ge=1, le=6)
    price: int = 1
    purchased: bool = False


class EquipInstance(BaseModel):
    """An owned equipment item either in inventory or equipped on an operator."""

    uid: str
    item_id: str
    is_golden: bool = False
    tier: int = Field(default=1, ge=1, le=6)
    give_bond_id: str | None = None


class OperatorInstance(BaseModel):
    """An owned operator unit on the bench or deployed on the battlefield."""

    uid: str
    chess_id: str
    char_id: str
    tier: int = Field(ge=1, le=6)
    is_golden: bool = False
    sell_price: int = 1
    bond_ids: list[str] = Field(default_factory=list)
    extra_bond_ids: list[str] = Field(default_factory=list)
    equip_slot_num: int = 2
    equips: list[EquipInstance] = Field(default_factory=list)
    is_ranged: bool = False
    # Board placement (None when on bench)
    tile_id: str | None = None
    direction: Direction | None = None
    garrison_stacks: int = 0
    is_summon: bool = False
    owner_uid: str | None = None


class BoardTile(BaseModel):
    """A single tile in the battlefield topology."""

    tile_id: str
    row: int
    col: int
    tile_type: TileType = TileType.MELEE
    occupant_uid: str | None = None


class SynergyState(BaseModel):
    """Live bond/synergy activation status and layer stacks."""

    bond_id: str
    unique_board_count: int = 0
    active_threshold: int = 3
    is_active: bool = False
    fixed_stacks: int = 0
    temp_stacks: int = 0

    @property
    def total_stacks(self) -> int:
        return self.fixed_stacks + self.temp_stacks


class PendingOption(BaseModel):
    """A selectable choice in strategy pick, triple reward, or crisis rounds."""

    option_idx: int
    kind: str  # "strategy" | "triple_operator" | "crisis_bounty" | "crisis_supply"
    ref_id: str
    label: str = ""
    tier: int | None = None


class AllySummary(BaseModel):
    """Compact teammate summary reserved for Phase 2 co-op multiplayer mode."""

    ally_id: str
    hp: int = 25
    active_bonds: dict[str, int] = Field(default_factory=dict)
    key_chess_ids: list[str] = Field(default_factory=list)
    shared_bounty_ids: list[str] = Field(default_factory=list)


class GameState(BaseModel):
    """Complete structured observation consumed by both Heuristic and Neural policies."""

    global_state: GlobalState = Field(default_factory=GlobalState)
    shop_operators: list[ShopOperatorSlot] = Field(default_factory=list)
    shop_equips: list[ShopEquipSlot] = Field(default_factory=list)
    bench: list[OperatorInstance] = Field(default_factory=list)
    board_units: list[OperatorInstance] = Field(default_factory=list)
    board_tiles: list[BoardTile] = Field(default_factory=list)
    inventory: list[EquipInstance] = Field(default_factory=list)
    synergies: dict[str, SynergyState] = Field(default_factory=dict)
    pending_options: list[PendingOption] = Field(default_factory=list)
    allies: list[AllySummary] = Field(default_factory=list)

    def deployed_count(self) -> int:
        return sum(1 for u in self.board_units if not u.is_summon)

    def unit_by_uid(self, uid: str) -> OperatorInstance | None:
        for unit in self.board_units:
            if unit.uid == uid:
                return unit
        for unit in self.bench:
            if unit.uid == uid:
                return unit
        return None

    def tile_by_id(self, tile_id: str) -> BoardTile | None:
        for tile in self.board_tiles:
            if tile.tile_id == tile_id:
                return tile
        return None
