"""Static Stronghold Protocol knowledge base loaded from processed PRTS data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class OperatorMeta(BaseModel):
    chess_id: str
    golden_chess_id: str | None = None
    char_id: str
    name: str
    tier: int
    profession: str = ""
    position: str = "MELEE"  # MELEE | RANGED
    bond_ids: list[str] = Field(default_factory=list)
    garrison_ids: list[str] = Field(default_factory=list)
    garrison_desc: str = ""
    equip_slot_num: int = 2
    purchase_price: int = 2
    sell_price: int = 1
    is_hidden: bool = False


class BondMeta(BaseModel):
    bond_id: str
    name: str
    active_count: int = 3
    active_condition: str = "BOARD"
    effect_id: str | None = None
    desc: str = ""
    no_stack: bool = False
    chess_ids: list[str] = Field(default_factory=list)


class EquipMeta(BaseModel):
    item_id: str
    golden_item_id: str | None = None
    trap_id: str = ""
    name: str
    tier: int = 1
    purchase_price: int = 1
    item_type: str = "EQUIP"
    effect_id: str | None = None
    effect_desc: str = ""
    give_bond_id: str | None = None
    can_give_bond: bool = False
    hide_in_shop: bool = False


class StrategyMeta(BaseModel):
    band_id: str
    initiator_name: str
    strategy_name: str = ""
    band_type: str = "GENERAL"
    total_hp: int = 25
    effect_id: str | None = None
    desc: str = ""
    relate_bonds: list[str] = Field(default_factory=list)


class ModeMeta(BaseModel):
    mode_id: str
    name: str
    code: str = ""
    mode_type: str = "SINGLE"  # SINGLE | MULTI | LOCAL
    difficulty: int = 1
    active_bond_ids: list[str] = Field(default_factory=list)
    shop_levels: dict[int, dict[str, Any]] = Field(default_factory=dict)


class BossMeta(BaseModel):
    boss_id: str
    enemy_id: str = ""
    name: str = ""
    hp_by_mode: dict[str, int] = Field(default_factory=dict)


class KnowledgeBase(BaseModel):
    """Structured Stronghold Protocol static database built from PRTS."""

    activity_id: str = "act3autochess"
    version: str = "V3_1_1"
    fetched_at: str = ""
    constants: dict[str, Any] = Field(default_factory=dict)
    operators: dict[str, OperatorMeta] = Field(default_factory=dict)
    bonds: dict[str, BondMeta] = Field(default_factory=dict)
    equips: dict[str, EquipMeta] = Field(default_factory=dict)
    strategies: dict[str, StrategyMeta] = Field(default_factory=dict)
    modes: dict[str, ModeMeta] = Field(default_factory=dict)
    bosses: dict[str, BossMeta] = Field(default_factory=dict)
    stages: dict[str, dict[str, Any]] = Field(default_factory=dict)
    crisis_choices: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path = "data/processed/stronghold_kb.json") -> KnowledgeBase:
        return cls.model_validate(json.loads(Path(path).read_text("utf-8")))

    def save(self, path: str | Path = "data/processed/stronghold_kb.json") -> None:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(self.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def operators_by_bond(self, bond_id: str) -> list[OperatorMeta]:
        return [op for op in self.operators.values() if bond_id in op.bond_ids]

    def operators_by_tier(self, tier: int) -> list[OperatorMeta]:
        return [op for op in self.operators.values() if op.tier == tier and not op.is_hidden]
