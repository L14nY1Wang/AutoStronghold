#!/usr/bin/env python3
"""MaaFramework runtime verification & calibration screenshot collector for AutoStronghold.

Reuses the project's `MaaEmulatorController` (which wraps MaaFramework's AdbController /
MaaTouch / screencap pipeline) instead of reimplementing ADB or minitouch protocols.

Modes:
  - check:        connect ADB, verify 1280x720 resolution, time N screencaps, save sample PNG
  - gesture-test: safe blank-area tap + swipe smoke test via MaaTouch
  - capture:      interactive calibration screenshot collector with numeric hotkeys + index.json
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import time
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any

from autostronghold.env.maa_controller import MaaControllerConfig, MaaEmulatorController

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET_RESOLUTION = (1280, 720)
DEFAULT_SAMPLE_OUT = "data/screenshots/check_sample_1280x720.png"
DEFAULT_CALIBRATION_DIR = "data/screenshots/calibration"

# Calibration hotkey metadata: key -> (label, description)
CALIBRATION_HOTKEYS: dict[str, tuple[str, str]] = {
    "1": ("strategy_pick", "初始策略 / 策略指令选择界面"),
    "2": ("prep", "休整期（商店 / 整备 / 部署）界面"),
    "3": ("triple_reward", "三合一升阶选卡界面"),
    "4": ("crisis_choice", "机变悬赏 / 危机抉择界面"),
    "5": ("battle", "战斗期界面"),
    "6": ("round_summary", "回合结算 / 战报界面"),
    "7": ("hidden_core", "隐秘核心 / 险境界面"),
    "8": ("lobby", "大厅 / 主界面"),
}


def _resolve_path(raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else (REPO_ROOT / path)


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def _frame_to_bgr_uint8(frame: Any) -> Any:
    """Convert MaaFramework cached_image (BGR numpy ndarray) into contiguous uint8 HWC BGR."""
    import numpy as np

    if frame is None:
        raise RuntimeError("MaaFramework 未返回有效图像（cached_image 为 None）。")
    raw = frame.asarray() if hasattr(frame, "asarray") else frame
    arr = np.asarray(raw)
    if arr.ndim == 3 and arr.shape[0] == 3 and arr.shape[1] > 3 and arr.shape[2] > 3:
        arr = np.transpose(arr, (1, 2, 0))
    if arr.ndim == 3 and arr.shape[2] == 4:
        arr = arr[..., :3]
    elif arr.ndim == 2:
        arr = np.stack([arr, arr, arr], axis=-1)
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise RuntimeError(f"不支持的截屏图像形状: {arr.shape}")
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    return np.ascontiguousarray(arr)


def _write_png_numpy(path: Path, rgb: Any) -> None:
    """Minimal stdlib PNG writer fallback (used only when Pillow/cv2 are unavailable)."""
    import numpy as np

    height, width, _ = rgb.shape
    scanlines = np.zeros((height, width * 3 + 1), dtype=np.uint8)
    scanlines[:, 1:] = rgb.reshape(height, width * 3)

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    payload = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(scanlines.tobytes(), 6))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(payload)


def _write_bgr_png(path: Path, bgr: Any) -> None:
    """Save BGR ndarray as PNG (RGB colors preserved)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
    except ImportError:
        Image = None  # type: ignore[assignment]

    if Image is not None:
        rgb = bgr[..., ::-1]
        Image.fromarray(rgb).save(path, format="PNG")
        return

    try:
        import cv2
    except ImportError:
        cv2 = None  # type: ignore[assignment]

    if cv2 is not None:
        if not cv2.imwrite(str(path), bgr):
            raise RuntimeError(f"cv2.imwrite 写入失败: {path}")
        return

    _write_png_numpy(path, bgr[..., ::-1])


def _save_frame_png(path: Path, frame: Any) -> tuple[int, int]:
    bgr = _frame_to_bgr_uint8(frame)
    height, width = bgr.shape[:2]
    _write_bgr_png(path, bgr)
    return width, height


def _build_controller(args: argparse.Namespace) -> MaaEmulatorController:
    config = MaaControllerConfig(
        adb_path=args.adb_path,
        address=args.address,
        resolution=TARGET_RESOLUTION,
    )
    return MaaEmulatorController(config)


def _run_check(args: argparse.Namespace) -> int:
    controller = _build_controller(args)
    controller.connect()
    print(f"[check] 已连接 ADB: {args.address}")

    latencies_ms: list[float] = []
    last_frame: Any = None
    for idx in range(1, args.iterations + 1):
        start = time.perf_counter()
        frame = controller.screencap()
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        latencies_ms.append(elapsed_ms)
        last_frame = frame
        print(f"[check] 第 {idx}/{args.iterations} 次截屏: {elapsed_ms:.2f} ms")

    if last_frame is None:
        print("[check][error] 未获取到任何截屏帧。", file=sys.stderr)
        return 1

    out_path = _resolve_path(args.sample_out)
    width, height = _save_frame_png(out_path, last_frame)

    avg_ms = sum(latencies_ms) / len(latencies_ms)
    fps = 1000.0 / avg_ms if avg_ms > 0 else float("inf")
    ratio_ok = width * 9 == height * 16
    print(
        f"[check] 截屏统计: {args.iterations} 次 | 平均延迟 {avg_ms:.2f} ms | "
        f"估算吞吐 {fps:.2f} FPS"
    )
    print(f"[check] 实际分辨率: {width}x{height} | 16:9={ratio_ok} | 样本截图: {out_path}")

    if (width, height) != TARGET_RESOLUTION:
        print(
            f"[check][error] 分辨率不符合要求: 期望 {TARGET_RESOLUTION[0]}x{TARGET_RESOLUTION[1]}，"
            f"实际 {width}x{height}。请检查 redroid_setup.sh 的启动参数。",
            file=sys.stderr,
        )
        return 1

    print("[check] PASS: 1280x720 分辨率与截屏链路验证通过。")
    return 0


def _run_gesture_test(args: argparse.Namespace) -> int:
    controller = _build_controller(args)
    controller.connect()
    print(f"[gesture] 已连接 ADB: {args.address}，开始 MaaTouch 触控自测...")

    tx, ty = args.tap_xy
    x1, y1, x2, y2 = args.swipe
    print(f"[gesture] 1) 点击安全空白区域坐标: ({tx}, {ty})")
    controller.click(tx, ty)
    time.sleep(args.touch_delay_ms / 1000.0)

    print(
        f"[gesture] 2) 在安全空白区域滑动: ({x1}, {y1}) -> ({x2}, {y2})，"
        f"时长 {args.swipe_duration_ms} ms"
    )
    controller.swipe(x1, y1, x2, y2, duration_ms=args.swipe_duration_ms)
    time.sleep(args.touch_delay_ms / 1000.0)

    frame = controller.screencap()
    bgr = _frame_to_bgr_uint8(frame)
    height, width = bgr.shape[:2]
    if (width, height) != TARGET_RESOLUTION:
        print(
            f"[gesture][error] 触控后截屏分辨率为 {width}x{height}，期望 1280x720。",
            file=sys.stderr,
        )
        return 1

    print("[gesture] PASS: MaaTouch 点击与滑动指令均已提交，触控后截屏回读正常（1280x720）。")
    print("[gesture] 提示: 可在 Android 开发者选项开启「显示点按操作反馈 / 指针位置」，"
          "或在运行 scrcpy 时目视确认点击/滑动反馈。")
    return 0


def _print_capture_menu(calibration_dir: Path, address: str) -> None:
    print()
    print("=== 标定截图采集器 (1280x720 PNG) ===")
    print(f"设备: {address}")
    print(f"输出目录: {calibration_dir}")
    print("快捷键:")
    for key, (label, desc) in CALIBRATION_HOTKEYS.items():
        print(f"  {key} = {label:<14} {desc}")
    print("  q = quit        退出采集并打印汇总")


def _load_index(index_path: Path, address: str) -> dict[str, Any]:
    if index_path.exists():
        try:
            data = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("entries"), list):
                data["device"] = {"address": address, "resolution": list(TARGET_RESOLUTION)}
                return data
        except (json.JSONDecodeError, OSError) as exc:
            print(f"[capture][warn] 无法解析已有索引 {index_path}: {exc}，将重建。", file=sys.stderr)
    return {
        "schema_version": 1,
        "device": {"address": address, "resolution": list(TARGET_RESOLUTION)},
        "total": 0,
        "entries": [],
    }


def _write_index(index_path: Path, index_data: dict[str, Any]) -> None:
    index_data["total"] = len(index_data["entries"])
    index_data["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    tmp_path = index_path.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(index_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp_path.replace(index_path)


def _next_seq(index_data: dict[str, Any]) -> int:
    entries = index_data.get("entries", [])
    existing = [int(e.get("seq", 0)) for e in entries if isinstance(e, dict)]
    return max(existing, default=0) + 1


def _run_capture(args: argparse.Namespace) -> int:
    controller = _build_controller(args)
    controller.connect()
    print(f"[capture] 已连接 ADB: {args.address}")

    calibration_dir = _resolve_path(args.calibration_dir)
    calibration_dir.mkdir(parents=True, exist_ok=True)
    index_path = calibration_dir / "index.json"
    index_data = _load_index(index_path, args.address)

    _print_capture_menu(calibration_dir, args.address)
    print("[capture] 提示: 输入数字快捷键后按 Enter 即可抓图；输入 q 退出。")

    captured_this_session = 0
    while True:
        try:
            choice = input("\n快捷键> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n[capture] 收到退出信号。")
            break

        if choice in {"q", "quit", "exit"}:
            break
        if choice in {"", "h", "?", "help"}:
            _print_capture_menu(calibration_dir, args.address)
            continue
        if choice not in CALIBRATION_HOTKEYS:
            print(f"[capture][warn] 未知快捷键: {choice!r}（有效: 1-8 或 q）")
            continue

        label, description = CALIBRATION_HOTKEYS[choice]
        start = time.perf_counter()
        frame = controller.screencap()
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        bgr = _frame_to_bgr_uint8(frame)
        height, width = bgr.shape[:2]
        if (width, height) != TARGET_RESOLUTION:
            print(
                f"[capture][error] 截屏分辨率为 {width}x{height}，期望 1280x720，已跳过保存。"
                "请检查 Redroid 分辨率配置。",
                file=sys.stderr,
            )
            continue

        now = datetime.now().astimezone()
        seq = _next_seq(index_data)
        filename = f"{seq:03d}_{label}_{now.strftime('%Y%m%d_%H%M%S')}.png"
        out_path = calibration_dir / filename
        _write_bgr_png(out_path, bgr)

        entry = {
            "seq": seq,
            "label": label,
            "description": description,
            "filename": filename,
            "path": _display_path(out_path),
            "width": width,
            "height": height,
            "captured_at": now.isoformat(timespec="seconds"),
            "adb_address": args.address,
            "capture_latency_ms": round(elapsed_ms, 2),
        }
        index_data["entries"].append(entry)
        _write_index(index_path, index_data)
        captured_this_session += 1
        print(
            f"[capture] 已保存 #{seq:03d} {label} -> {out_path.name} "
            f"({elapsed_ms:.1f} ms | 累计 {len(index_data['entries'])} 张)"
        )

    print(
        f"[capture] 完成本次采集 {captured_this_session} 张 | 目录: {calibration_dir} | "
        f"索引: {index_path} | 总记录: {len(index_data['entries'])}"
    )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="verify_maa.py",
        description=(
            "AutoStronghold Ubuntu 运行端 MaaFramework 验证与标定截图采集工具 "
            "（复用 MaaEmulatorController / MaaTouch / ADB 截屏链路）。"
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--mode",
        choices=("check", "gesture-test", "capture"),
        default="check",
        help="运行模式: check=分辨率/截屏延迟检查; gesture-test=触控自测; capture=标定抓图",
    )
    parser.add_argument(
        "--address",
        default="127.0.0.1:5555",
        help="ADB 设备地址（多实例时改为对应端口，如 127.0.0.1:5556）",
    )
    parser.add_argument("--adb-path", default="adb", help="adb 可执行文件路径")

    check_group = parser.add_argument_group("check 模式参数")
    check_group.add_argument(
        "--iterations",
        type=int,
        default=5,
        help="截屏耗时测试次数",
    )
    check_group.add_argument(
        "--sample-out",
        default=DEFAULT_SAMPLE_OUT,
        help="样本截图输出路径（相对仓库根目录或绝对路径）",
    )

    gesture_group = parser.add_argument_group("gesture-test 模式参数")
    gesture_group.add_argument(
        "--tap-xy",
        nargs=2,
        type=int,
        default=(640, 36),
        metavar=("X", "Y"),
        help="安全空白区域点击坐标（默认屏幕顶部安全留白区）",
    )
    gesture_group.add_argument(
        "--swipe",
        nargs=4,
        type=int,
        default=(200, 36, 400, 36),
        metavar=("X1", "Y1", "X2", "Y2"),
        help="安全空白区域滑动起止坐标",
    )
    gesture_group.add_argument(
        "--swipe-duration-ms",
        type=int,
        default=300,
        help="滑动手势持续时间（毫秒）",
    )
    gesture_group.add_argument(
        "--touch-delay-ms",
        type=int,
        default=250,
        help="点击与滑动之间的等待间隔（毫秒）",
    )

    capture_group = parser.add_argument_group("capture 模式参数")
    capture_group.add_argument(
        "--calibration-dir",
        default=DEFAULT_CALIBRATION_DIR,
        help="标定截图输出目录（相对仓库根目录或绝对路径）",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.iterations < 1:
        parser.error("--iterations 必须 >= 1")
    if args.swipe_duration_ms < 1:
        parser.error("--swipe-duration-ms 必须 >= 1")

    try:
        if args.mode == "check":
            return _run_check(args)
        if args.mode == "gesture-test":
            return _run_gesture_test(args)
        return _run_capture(args)
    except (RuntimeError, ConnectionError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
