"""Unit tests for GameState, legal action enumeration, and KnowledgeBase loading."""

from pathlib import Path

from autostronghold.schema import (
    ActionType,
    BoardTile,
    GamePhase,
    GameState,
    GlobalState,
    KnowledgeBase,
    OperatorInstance,
    ShopOperatorSlot,
    TileType,
    enumerate_legal_actions,
)


def test_ranged_can_deploy_on_melee_but_melee_cannot_on_ranged() -> None:
    state = GameState(
        global_state=GlobalState(phase=GamePhase.PREP, gold=0, deploy_limit=8),
        bench=[
            OperatorInstance(uid="u_melee", chess_id="c1", char_id="ch1", tier=1, is_ranged=False),
            OperatorInstance(uid="u_ranged", chess_id="c2", char_id="ch2", tier=1, is_ranged=True),
        ],
        board_tiles=[
            BoardTile(tile_id="melee_0", row=1, col=1, tile_type=TileType.MELEE),
            BoardTile(tile_id="ranged_0", row=0, col=1, tile_type=TileType.RANGED),
        ],
    )
    actions = enumerate_legal_actions(state)
    deploys = {(a.unit_uid, a.tile_id) for a in actions if a.action_type == ActionType.DEPLOY_OR_MOVE}
    assert ("u_melee", "melee_0") in deploys
    assert ("u_melee", "ranged_0") not in deploys
    assert ("u_ranged", "melee_0") in deploys
    assert ("u_ranged", "ranged_0") in deploys


def test_triple_purchase_allowed_when_bench_is_full() -> None:
    bench = [
        OperatorInstance(uid=f"u{i}", chess_id="target" if i < 2 else f"other_{i}", char_id=f"c{i}", tier=1)
        for i in range(10)
    ]
    state = GameState(
        global_state=GlobalState(phase=GamePhase.PREP, gold=5, max_bench_size=10),
        bench=bench,
        shop_operators=[
            ShopOperatorSlot(slot_idx=0, chess_id="target", char_id="c0", tier=1, price=2),
            ShopOperatorSlot(slot_idx=1, chess_id="unrelated", char_id="cx", tier=1, price=2),
        ],
    )
    actions = enumerate_legal_actions(state)
    buy_slots = {a.slot_idx for a in actions if a.action_type == ActionType.BUY_OPERATOR}
    assert buy_slots == {0}


def test_processed_knowledge_base_integrity() -> None:
    kb_path = Path("data/processed/stronghold_kb.json")
    assert kb_path.exists(), "Run `uv run autostronghold-fetch` first to generate stronghold_kb.json"
    kb = KnowledgeBase.load(kb_path)
    assert kb.activity_id == "act3autochess"
    assert len(kb.operators) >= 100
    assert len(kb.bonds) >= 20
    assert len(kb.equips) >= 50
    assert len(kb.strategies) >= 40
    assert "mode_single_20" in kb.modes
    assert "mode_multi_abyss" in kb.modes


def test_icon_manifest_integrity() -> None:
    import json

    manifest_path = Path("data/processed/icon_manifest.json")
    assert manifest_path.exists(), "Run `uv run autostronghold-fetch-icons` first"
    manifest = json.loads(manifest_path.read_text("utf-8"))
    assert manifest["bonds"]["succeeded"] == 26
    assert manifest["equips"]["succeeded"] == 70
    assert manifest["operators"]["succeeded"] == 144

