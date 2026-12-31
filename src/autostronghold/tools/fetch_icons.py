"""Fetch static icons for Arknights Stronghold Protocol from PRTS.

Downloads:
1. Operator avatars from PRTS static torappu assets (`assets/char_avatar/{char_id}.png`,
   with `_2` suffix fallback and PRTS Wiki `File:头像_{name}.png` API fallback).
2. Bond icons via PRTS Wiki MediaWiki API (`File:卫戍协议 盟约 {name}.png`).
3. Equipment icons via PRTS Wiki MediaWiki API (`File:卫戍协议 道具 {name}.png`).

Supports concurrent downloads (ThreadPoolExecutor), retries with backoff,
checkpoint resume (skip existing non-empty files unless `--force`), and outputs
a manifest at `data/processed/icon_manifest.json`.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PRTS_WIKI_API = "https://prts.wiki/api.php"
TORAPPU_BASE = "https://torappu.prts.wiki/assets"
USER_AGENT = "AutoStronghold/0.1 (research project; icon-fetcher)"
DEFAULT_WORKERS = 8
MAX_RETRIES = 3
REQUEST_TIMEOUT = 20
API_BATCH_SIZE = 50
_RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}


def _http_get(url: str, timeout: int = REQUEST_TIMEOUT) -> bytes:
    """GET raw bytes from URL with retry/backoff on transient network errors."""
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                content_type = resp.headers.get("Content-Type", "").lower()
                if "text/html" in content_type or raw.lstrip().startswith(b"<html"):
                    raise ValueError(f"Unexpected HTML response from {url}")
                return raw
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code not in _RETRYABLE_HTTP_CODES:
                raise
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last_exc = exc

        if attempt + 1 < MAX_RETRIES:
            time.sleep(0.5 * (2**attempt))

    assert last_exc is not None
    raise last_exc


def _http_head(url: str, timeout: int = REQUEST_TIMEOUT) -> bool:
    """Check whether a URL returns 200 OK."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
        return False


def _normalize_wiki_title(title: str) -> str:
    """Normalize a MediaWiki file title for lookup (strip namespace, unify spaces)."""
    cleaned = title.strip()
    for prefix in ("File:", "file:", "文件:"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    return " ".join(cleaned.replace("_", " ").split())


def _api_query_imageinfo(titles: list[str]) -> dict[str, str]:
    """Resolve a batch of MediaWiki File: titles to direct image URLs."""
    normalized_to_original: dict[str, str] = {
        _normalize_wiki_title(t): t for t in titles
    }
    result: dict[str, str] = {}

    for start in range(0, len(titles), API_BATCH_SIZE):
        batch = titles[start : start + API_BATCH_SIZE]
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "prop": "imageinfo",
                "iiprop": "url",
                "titles": "|".join(batch),
                "format": "json",
            }
        )
        url = f"{PRTS_WIKI_API}?{params}"
        raw = _http_get(url)
        payload = json.loads(raw.decode("utf-8"))
        pages = payload.get("query", {}).get("pages", {})
        for page in pages.values():
            info_list = page.get("imageinfo") or []
            if not info_list:
                continue
            direct_url = info_list[0].get("url")
            if not direct_url:
                continue
            original = normalized_to_original.get(_normalize_wiki_title(page["title"]))
            if original is not None:
                result[original] = str(direct_url)

    return result


def _write_file_atomic(dest: Path, raw: bytes) -> None:
    """Write downloaded bytes atomically so interrupted downloads never look complete."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.name}.tmp")
    tmp.write_bytes(raw)
    tmp.replace(dest)


def _download_to_file(
    candidates: list[str],
    dest: Path,
    force: bool,
) -> tuple[bool, str]:
    """Download from the first working URL candidate into dest."""
    if not force and dest.exists() and dest.stat().st_size > 0:
        return True, candidates[0] if candidates else ""

    last_url = candidates[0] if candidates else ""
    for url in candidates:
        last_url = url
        try:
            raw = _http_get(url)
            if raw:
                _write_file_atomic(dest, raw)
                return True, url
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, ValueError):
            continue
    return False, last_url


def _resolve_operator_fallback(name: str) -> list[str]:
    """Resolve operator avatar via PRTS Wiki API `File:头像_{name}.png` fallback."""
    if not name or name == "None":
        return []
    candidate_titles = [f"File:头像_{name}.png", f"File:头像 {name}.png"]
    resolved = _api_query_imageinfo(candidate_titles)
    return [url for url in resolved.values() if url]


def _preserve_cached_operator_url(
    dest: Path,
    old_item: dict[str, Any] | None,
    char_id: str,
) -> str | None:
    """Reuse previously recorded URL when an existing file is skipped during resume."""
    if old_item and old_item.get("ok") and old_item.get("path") == str(dest):
        old_url = str(old_item.get("url") or "")
        if old_url:
            return old_url
    return None


def _fetch_operator(
    chess_id: str,
    meta: dict[str, Any],
    out_dir: Path,
    force: bool,
    old_items: dict[str, dict[str, Any]],
    fallback_cache: dict[str, list[str]],
) -> tuple[str, dict[str, Any]]:
    name = str(meta.get("name") or "")
    char_id = str(meta.get("char_id") or "")
    dest = out_dir / f"{chess_id}.png"

    if not char_id or char_id == "None":
        return chess_id, {
            "name": name,
            "path": "",
            "url": "",
            "ok": False,
        }

    if not force and dest.exists() and dest.stat().st_size > 0:
        cached_url = _preserve_cached_operator_url(dest, old_items.get(chess_id), char_id)
        if cached_url:
            return chess_id, {
                "name": name,
                "path": str(dest),
                "url": cached_url,
                "ok": True,
            }
        candidates = [
            f"{TORAPPU_BASE}/char_avatar/{char_id}.png",
            f"{TORAPPU_BASE}/char_avatar/{char_id}_2.png",
        ]
        for url in candidates:
            if _http_head(url):
                cached_url = url
                break
        if not cached_url and (dir_cache := fallback_cache.get(name)):
            cached_url = dir_cache[0]
        cached_url = cached_url or candidates[0]
        return chess_id, {
            "name": name,
            "path": str(dest),
            "url": cached_url,
            "ok": True,
        }

    direct_candidates = [
        f"{TORAPPU_BASE}/char_avatar/{char_id}.png",
        f"{TORAPPU_BASE}/char_avatar/{char_id}_2.png",
    ]
    last_url = direct_candidates[0]
    for url in direct_candidates:
        last_url = url
        try:
            raw = _http_get(url)
            if raw:
                _write_file_atomic(dest, raw)
                return chess_id, {
                    "name": name,
                    "path": str(dest),
                    "url": url,
                    "ok": True,
                }
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, ValueError):
            continue

    # Fallback to PRTS Wiki API `File:头像_{name}.png`
    fallback_urls = _resolve_operator_fallback(name)
    if name not in fallback_cache:
        fallback_cache[name] = fallback_urls
    for url in fallback_urls:
        last_url = url
        try:
            raw = _http_get(url)
            if raw:
                _write_file_atomic(dest, raw)
                return chess_id, {
                    "name": name,
                    "path": str(dest),
                    "url": url,
                    "ok": True,
                }
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, ValueError):
            continue

    return chess_id, {
        "name": name,
        "path": "",
        "url": last_url,
        "ok": False,
    }


def _fetch_wiki_asset(
    asset_id: str,
    name: str,
    url: str | None,
    out_dir: Path,
    force: bool,
    old_items: dict[str, dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    dest = out_dir / f"{asset_id}.png"
    if not url:
        return asset_id, {
            "name": name,
            "path": "",
            "url": "",
            "ok": False,
        }

    if not force and dest.exists() and dest.stat().st_size > 0:
        old_item = old_items.get(asset_id)
        final_url = (
            str(old_item.get("url"))
            if old_item and old_item.get("ok") and old_item.get("path") == str(dest)
            and old_item.get("url")
            else url
        )
        return asset_id, {
            "name": name,
            "path": str(dest),
            "url": final_url,
            "ok": True,
        }

    ok, used_url = _download_to_file([url], dest, force)
    return asset_id, {
        "name": name,
        "path": str(dest) if ok else "",
        "url": used_url,
        "ok": ok,
    }


def _build_section(items: dict[str, dict[str, Any]], total: int) -> dict[str, Any]:
    succeeded = sum(1 for item in items.values() if item.get("ok"))
    failed = [asset_id for asset_id, item in items.items() if not item.get("ok")]
    return {
        "total": total,
        "succeeded": succeeded,
        "failed": failed,
        "items": items,
    }


def fetch_icons(
    kb_path: Path,
    assets_dir: Path,
    manifest_path: Path,
    workers: int = DEFAULT_WORKERS,
    force: bool = False,
) -> dict[str, Any]:
    """Download all icon categories and write icon_manifest.json."""
    kb = json.loads(kb_path.read_text("utf-8"))
    operators_kb: dict[str, Any] = kb.get("operators", {})
    bonds_kb: dict[str, Any] = kb.get("bonds", {})
    equips_kb: dict[str, Any] = kb.get("equips", {})

    old_items: dict[str, dict[str, dict[str, Any]]] = {"operators": {}, "bonds": {}, "equips": {}}
    if manifest_path.exists() and not force:
        try:
            old_manifest = json.loads(manifest_path.read_text("utf-8"))
            for section in old_items:
                sec = old_manifest.get(section, {})
                if isinstance(sec.get("items"), dict):
                    old_items[section] = sec["items"]
        except (OSError, ValueError):
            pass

    ops_dir = assets_dir / "operators"
    bonds_dir = assets_dir / "bonds"
    equips_dir = assets_dir / "equips"
    ops_dir.mkdir(parents=True, exist_ok=True)
    bonds_dir.mkdir(parents=True, exist_ok=True)
    equips_dir.mkdir(parents=True, exist_ok=True)

    # Resolve bond and equip titles via MediaWiki API in batch
    bond_titles = [
        f"File:卫戍协议 盟约 {meta.get('name') or ''!s}.png"
        for meta in bonds_kb.values()
    ]
    bond_resolved = _api_query_imageinfo(bond_titles) if bond_titles else {}

    equip_titles = [
        f"File:卫戍协议 道具 {meta.get('name') or ''!s}.png"
        for meta in equips_kb.values()
    ]
    equip_resolved = _api_query_imageinfo(equip_titles) if equip_titles else {}

    # Secondary fallback for bonds/equips if any primary title was missing
    missing_bond_titles = [t for t in bond_titles if t not in bond_resolved]
    if missing_bond_titles:
        fallback_bonds = [t.replace("File:卫戍协议 盟约 ", "File:卫戍协议_盟约_") for t in missing_bond_titles]
        for orig, url in _api_query_imageinfo(fallback_bonds).items():
            bond_resolved[f"File:卫戍协议 盟约 {orig.removeprefix('卫戍协议_盟约_').removesuffix('.png')}.png"] = url

    missing_equip_titles = [t for t in equip_titles if t not in equip_resolved]
    if missing_equip_titles:
        fallback_equips = [t.replace("File:卫戍协议 道具 ", "File:卫戍协议 装备 ") for t in missing_equip_titles]
        for orig, url in _api_query_imageinfo(fallback_equips).items():
            equip_resolved[f"File:卫戍协议 道具 {orig.removeprefix('卫戍协议_装备_').removesuffix('.png')}.png"] = url

    # Build task list for concurrent execution
    fallback_cache: dict[str, list[str]] = {}
    with ThreadPoolExecutor(max_workers=workers) as executor:
        op_futures = {
            executor.submit(
                _fetch_operator,
                chess_id,
                meta,
                ops_dir,
                force,
                old_items["operators"],
                fallback_cache,
            ): chess_id
            for chess_id, meta in operators_kb.items()
        }
        bond_futures = {
            executor.submit(
                _fetch_wiki_asset,
                bond_id,
                str(meta.get("name") or ""),
                bond_resolved.get(
                    f"File:卫戍协议 盟约 {meta.get('name') or ''!s}.png"
                ),
                bonds_dir,
                force,
                old_items["bonds"],
            ): bond_id
            for bond_id, meta in bonds_kb.items()
        }
        equip_futures = {
            executor.submit(
                _fetch_wiki_asset,
                item_id,
                str(meta.get("name") or ""),
                equip_resolved.get(
                    f"File:卫戍协议 道具 {meta.get('name') or ''!s}.png"
                ),
                equips_dir,
                force,
                old_items["equips"],
            ): item_id
            for item_id, meta in equips_kb.items()
        }

        operator_items: dict[str, dict[str, Any]] = {}
        for future, fallback_id in op_futures.items():
            _, item = future.result()
            operator_items[fallback_id] = item

        bond_items: dict[str, dict[str, Any]] = {}
        for future, fallback_id in bond_futures.items():
            _, item = future.result()
            bond_items[fallback_id] = item

        equip_items: dict[str, dict[str, Any]] = {}
        for future, fallback_id in equip_futures.items():
            _, item = future.result()
            equip_items[fallback_id] = item

    manifest = {
        "fetched_at": datetime.now(UTC).isoformat(),
        "operators": _build_section(operator_items, len(operators_kb)),
        "bonds": _build_section(bond_items, len(bonds_kb)),
        "equips": _build_section(equip_items, len(equips_kb)),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Fetch PRTS static icons for Stronghold Protocol.")
    parser.add_argument(
        "--kb",
        type=Path,
        default=Path("data/processed/stronghold_kb.json"),
        help="Path to stronghold_kb.json.",
    )
    parser.add_argument(
        "--assets-dir",
        type=Path,
        default=Path("data/assets"),
        help="Directory for downloaded icons.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/processed/icon_manifest.json"),
        help="Output path for icon_manifest.json.",
    )
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="Thread pool size.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download icons even if non-empty files already exist.",
    )
    args = parser.parse_args(argv)

    print(f"[1/2] Loading knowledge base from {args.kb}...")
    print(f"[2/2] Downloading icons with {args.workers} workers -> {args.assets_dir}...")
    manifest = fetch_icons(
        kb_path=args.kb,
        assets_dir=args.assets_dir,
        manifest_path=args.manifest,
        workers=args.workers,
        force=args.force,
    )

    for section in ("operators", "bonds", "equips"):
        sec = manifest[section]
        print(f"  {section}: {sec['succeeded']}/{sec['total']} succeeded")
        if sec["failed"]:
            print(f"    failed ({len(sec['failed'])}): {sec['failed']}")
    print(f"Saved manifest to {args.manifest}")


if __name__ == "__main__":
    main()
