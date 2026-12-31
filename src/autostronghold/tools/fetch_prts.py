"""Fetch and normalize Arknights Stronghold Protocol data from PRTS.

Pulls two complementary sources:
1. Official game tables hosted by PRTS (`https://torappu.prts.wiki/gamedata/latest/excel/`)
   for exact numeric configs (operators, bonds, equips, strategies, shop tables, modes, bosses).
2. PRTS Wiki MediaWiki API (`https://prts.wiki/api.php`) for human-written rules,
   hidden-core mechanics, map layouts, and patch notes.
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from autostronghold.schema.knowledge import (
    BondMeta,
    BossMeta,
    EquipMeta,
    KnowledgeBase,
    ModeMeta,
    OperatorMeta,
    StrategyMeta,
)

TORAPPU_BASE = "https://torappu.prts.wiki/gamedata/latest/excel"
PRTS_WIKI_API = "https://prts.wiki/api.php"
USER_AGENT = "AutoStronghold/0.1 (research project)"

WIKI_PAGES = [
    "卫戍协议/帮助v2",
    "卫戍协议·规程/战场一览",
    "卫戍协议·规程/PRTS盟约记录/机变阶段",
    "卫戍协议·规程/PRTS盟约记录/敌方资料",
    "卫戍协议·规程/更新记录",
]

_RICH_TAG_RE = re.compile(r"</?@?[^>]+>")


def strip_rich_tags(text: str | None) -> str:
    if not text:
        return ""
    cleaned = text.replace("\\n", "\n")
    return _RICH_TAG_RE.sub("", cleaned).strip()


def _download_json(url: str, dest: Path, force: bool = False, timeout: int = 60) -> Any:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        return json.loads(dest.read_text("utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    dest.write_bytes(raw)
    return json.loads(raw.decode("utf-8"))


def _extract_enemy_names(enemy_handbook: dict[str, Any] | None) -> dict[str, str]:
    if not enemy_handbook:
        return {}
    names: dict[str, str] = {}
    enemy_data = enemy_handbook.get("enemyData", {})
    if isinstance(enemy_data, dict):
        for eid, info in enemy_data.items():
            if isinstance(info, dict) and info.get("name"):
                names[eid] = str(info["name"])
    return names


def build_knowledge_base(
    activity_table: dict[str, Any],
    character_table: dict[str, Any],
    enemy_handbook: dict[str, Any] | None = None,
    activity_id: str = "act3autochess",
    version: str | None = None,
) -> KnowledgeBase:
    """Normalize raw PRTS official tables into a typed KnowledgeBase."""
    autochess_root = activity_table["activity"]["AUTOCHESS"]
    act_versions = autochess_root[activity_id]
    selected_ver = version or max(act_versions.keys())
    season = act_versions[selected_ver]
    acd = activity_table.get("autoChessData", {})

    # Tier pricing lookup (tier -> (buy_price, sell_price))
    tier_prices: dict[int, tuple[int, int]] = {}
    for tier_str, entries in season.get("shopCharChessInfoData", {}).items():
        tier = int(tier_str)
        base_entry = next((e for e in entries if not e.get("isGolden")), entries[0])
        tier_prices[tier] = (
            int(base_entry.get("purchasePrice", 2)),
            int(base_entry.get("chessSoldPrice", 1)),
        )

    # 1. Operators (156+ shop operators joined with charChessDataDict & character_table)
    char_chess_dict = season.get("charChessDataDict", {})
    garrison_dict = season.get("garrisonDataDict", {})
    operators: dict[str, OperatorMeta] = {}
    for chess_id, shop_item in season.get("charShopChessDatas", {}).items():
        detail = char_chess_dict.get(chess_id, {})
        char_id = str(shop_item.get("charId", ""))
        char_info = character_table.get(char_id, {})
        tier = int(shop_item.get("chessLevel", 1))
        buy_price, sell_price = tier_prices.get(tier, (2, 1))
        garrison_ids = list(detail.get("garrisonIds") or [])
        garrison_desc = strip_rich_tags(detail.get("desc"))
        if not garrison_desc and garrison_ids:
            garrison_desc = " / ".join(
                strip_rich_tags(garrison_dict.get(gid, {}).get("garrisonDesc"))
                for gid in garrison_ids
                if gid in garrison_dict
            )

        operators[chess_id] = OperatorMeta(
            chess_id=chess_id,
            golden_chess_id=shop_item.get("goldenChessId"),
            char_id=char_id,
            name=str(char_info.get("name") or char_id),
            tier=tier,
            profession=str(char_info.get("profession", "")),
            position=str(char_info.get("position", "MELEE")),
            bond_ids=list(detail.get("bondIds") or []),
            garrison_ids=garrison_ids,
            garrison_desc=garrison_desc,
            equip_slot_num=int(detail.get("equipSlotNum", 2)),
            purchase_price=buy_price,
            sell_price=sell_price,
            is_hidden=bool(shop_item.get("isHidden", False)),
        )

    # 2. Bonds / Synergies
    bonds: dict[str, BondMeta] = {}
    for bond_id, info in season.get("bondInfoDict", {}).items():
        bonds[bond_id] = BondMeta(
            bond_id=bond_id,
            name=str(info.get("name", bond_id)),
            active_count=int(info.get("activeCount", 3)),
            active_condition=str(info.get("activeCondition", "BOARD")),
            effect_id=info.get("effectId"),
            desc=strip_rich_tags(info.get("desc")),
            no_stack=bool(info.get("noStack", False)),
            chess_ids=list(info.get("chessIdList") or []),
        )

    # 3. Equipment & consumable items
    trap_chess_dict = season.get("trapChessDataDict", {})
    effect_info_dict = season.get("effectInfoDataDict", {})
    equips: dict[str, EquipMeta] = {}
    for item_id, shop_eq in season.get("trapShopChessDatas", {}).items():
        detail = trap_chess_dict.get(item_id, {})
        trap_id = str(shop_eq.get("trapId") or detail.get("charId") or "")
        effect_id = detail.get("effectId")
        effect_info = effect_info_dict.get(effect_id, {}) if effect_id else {}
        trap_char = character_table.get(trap_id, {})
        name = str(effect_info.get("effectName") or trap_char.get("name") or item_id)
        equips[item_id] = EquipMeta(
            item_id=item_id,
            golden_item_id=shop_eq.get("goldenItemId"),
            trap_id=trap_id,
            name=name,
            tier=int(shop_eq.get("itemLevel", 1)),
            purchase_price=int(detail.get("purchasePrice", 1)),
            item_type=str(shop_eq.get("itemType", "EQUIP")),
            effect_id=effect_id,
            effect_desc=strip_rich_tags(effect_info.get("effectDesc")),
            give_bond_id=detail.get("giveBondId"),
            can_give_bond=bool(detail.get("canGiveBond", False)),
            hide_in_shop=bool(shop_eq.get("hideInShop", False)),
        )

    # 4. Strategies (Bands)
    band_meta_dict = acd.get("bandDataDict", {})
    strategies: dict[str, StrategyMeta] = {}
    for band_id, info in season.get("bandDataListDict", {}).items():
        base_meta = band_meta_dict.get(band_id, {})
        eff_id = info.get("effectId")
        eff_info = effect_info_dict.get(eff_id, {}) if eff_id else {}
        strategies[band_id] = StrategyMeta(
            band_id=band_id,
            initiator_name=str(base_meta.get("bandName") or band_id),
            strategy_name=str(eff_info.get("effectName") or ""),
            band_type=str(info.get("bandType", "GENERAL")),
            total_hp=int(info.get("totalHp", 25)),
            effect_id=eff_id,
            desc=strip_rich_tags(info.get("bandDesc") or eff_info.get("effectDesc")),
            relate_bonds=list(info.get("relateBondList") or []),
        )

    # 5. Modes & Shop level tables
    shop_levels_by_mode = season.get("shopLevelDataDict", {})
    modes: dict[str, ModeMeta] = {}
    for mode_id, info in season.get("modeDataDict", {}).items():
        raw_levels = shop_levels_by_mode.get(mode_id, {})
        parsed_levels = {int(lv): data for lv, data in raw_levels.items()}
        modes[mode_id] = ModeMeta(
            mode_id=mode_id,
            name=str(info.get("name", mode_id)),
            code=str(info.get("code") or ""),
            mode_type=str(info.get("modeType", "SINGLE")),
            difficulty=int(info.get("difficulty", 1)),
            active_bond_ids=list(info.get("activeBondIdList") or []),
            shop_levels=parsed_levels,
        )

    # 6. Bosses
    enemy_names = _extract_enemy_names(enemy_handbook)
    acd_bosses = acd.get("bossInfoDict", {})
    bosses: dict[str, BossMeta] = {}
    for boss_id, info in season.get("bossInfoDict", {}).items():
        ref = acd_bosses.get(boss_id, {})
        enemy_id = str(ref.get("enemyId", ""))
        hb_id = str(ref.get("handbookEnemyId") or enemy_id)
        bosses[boss_id] = BossMeta(
            boss_id=boss_id,
            enemy_id=enemy_id,
            name=enemy_names.get(hb_id, enemy_id or boss_id),
            hp_by_mode={k: int(v) for k, v in (info.get("bloodDataDict") or {}).items()},
        )

    return KnowledgeBase(
        activity_id=activity_id,
        version=selected_ver,
        fetched_at=datetime.now(UTC).isoformat(),
        constants=dict(season.get("constData", {})),
        operators=operators,
        bonds=bonds,
        equips=equips,
        strategies=strategies,
        modes=modes,
        bosses=bosses,
        stages=dict(season.get("stageDatasDict", {})),
        crisis_choices=dict(season.get("effectChoiceInfoDict", {})),
    )


def fetch_wiki_docs(titles: list[str] = WIKI_PAGES) -> dict[str, dict[str, str]]:
    """Download human-readable Stronghold Protocol documentation from PRTS Wiki API."""
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content|timestamp",
            "rvslots": "main",
            "titles": "|".join(titles),
            "format": "json",
        }
    )
    req = urllib.request.Request(f"{PRTS_WIKI_API}?{params}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    docs: dict[str, dict[str, str]] = {}
    for page in payload.get("query", {}).get("pages", {}).values():
        revs = page.get("revisions")
        if not revs:
            continue
        docs[page["title"]] = {
            "timestamp": revs[0].get("timestamp", ""),
            "wikitext": revs[0]["slots"]["main"]["*"],
        }
    return docs


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Fetch PRTS Stronghold Protocol static data.")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--activity-id", default="act3autochess")
    parser.add_argument("--version", default=None, help="Season version (defaults to latest).")
    parser.add_argument("--force", action="store_true", help="Re-download raw JSON tables.")
    parser.add_argument("--skip-wiki", action="store_true", help="Skip PRTS Wiki wikitext fetch.")
    args = parser.parse_args(argv)

    print("[1/3] Loading PRTS official gamedata tables...")
    activity_table = _download_json(
        f"{TORAPPU_BASE}/activity_table.json", args.raw_dir / "activity_table.json", args.force
    )
    character_table = _download_json(
        f"{TORAPPU_BASE}/character_table.json", args.raw_dir / "character_table.json", args.force
    )
    enemy_handbook = None
    try:
        enemy_handbook = _download_json(
            f"{TORAPPU_BASE}/enemy_handbook_table.json",
            args.raw_dir / "enemy_handbook_table.json",
            args.force,
        )
    except (OSError, ValueError) as exc:
        print(f"  [warn] Optional enemy_handbook_table.json unavailable: {exc}")

    print("[2/3] Normalizing Stronghold Protocol knowledge base...")
    kb = build_knowledge_base(
        activity_table=activity_table,
        character_table=character_table,
        enemy_handbook=enemy_handbook,
        activity_id=args.activity_id,
        version=args.version,
    )
    kb_path = args.out_dir / "stronghold_kb.json"
    kb.save(kb_path)
    print(
        f"  Saved {kb_path} ({kb.activity_id}/{kb.version}): "
        f"{len(kb.operators)} operators, {len(kb.bonds)} bonds, {len(kb.equips)} equips, "
        f"{len(kb.strategies)} strategies, {len(kb.modes)} modes, {len(kb.bosses)} bosses."
    )

    if not args.skip_wiki:
        print("[3/3] Fetching PRTS Wiki rules & battlefield docs...")
        wiki_docs = fetch_wiki_docs()
        wiki_path = args.out_dir / "wiki_docs.json"
        wiki_path.parent.mkdir(parents=True, exist_ok=True)
        wiki_path.write_text(json.dumps(wiki_docs, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  Saved {wiki_path} ({len(wiki_docs)} pages).")


if __name__ == "__main__":
    main()
