#!/usr/bin/env bash
# shellcheck shell=bash
# AutoStronghold - Ubuntu + AMD RX 6750 GRE 12GB (Mesa / /dev/dri) Redroid 部署脚本
#
# 设计要点:
# - 宿主机为 x86_64 Ubuntu + AMD RX 6750 GRE 12GB: 图形路径使用 Linux amdgpu 驱动 + Mesa (RADV/RadeonSI),
#   通过 /dev/dri 挂载实现硬件渲染, 无需安装 NVIDIA Container Toolkit / nvidia runtime。
# - 强制固定 1280x720 (16:9): androidboot.redroid_width=1280 androidboot.redroid_height=720 androidboot.redroid_dpi=240。
# - 支持 --gpu-mode host|guest: host 挂载 /dev/dri 走 AMD GPU; guest 回退软件渲染以防兼容性问题。
# - x86_64 宿主机运行 ARM64 架构的明日方舟官服 APK 需要 ARM 转译支持（libndk / libhoudini）。
#   默认镜像 erstt/redroid:12.0.0_ndk_ChromeOS；可通过 REDROID_IMAGE 环境变量或 --image 覆写:
#     - libndk:      erstt/redroid:12.0.0_ndk_ChromeOS / ghcr.io/codysk/redroid:13_ndk
#     - libhoudini:  erstt/redroid:12.0.0_houdini_WSA
#     - 无 ARM 转译: redroid/redroid:12.0.0_64only-latest (仅用于纯 x86_64 测试, 不能直接运行 ARM 官服 APK)
# - 启动前自动检查 binderfs / binder_linux / ashmem_linux 内核模块提示;
#   已默认传 androidboot.use_memfd=true，以兼容没有 ashmem_linux 的现代内核。
# - 支持多实例: 通过 --name / --port / --data-dir 或 REDROID_CONTAINER / REDROID_ADB_HOST_PORT /
#   REDROID_DATA_DIR 区分容器名、宿主机 ADB 端口与持久化数据目录。

set -euo pipefail

ADB_BIN="${ADB_BIN:-adb}"

CONTAINER="${REDROID_CONTAINER:-redroid-main}"
ADB_PORT="${REDROID_ADB_HOST_PORT:-5555}"
ADB_BIND_ADDR="${REDROID_ADB_BIND_ADDR:-127.0.0.1}"
IMAGE="${REDROID_IMAGE:-erstt/redroid:12.0.0_ndk_ChromeOS}"
GPU_MODE="${REDROID_GPU_MODE:-host}"
GPU_NODE="${REDROID_GPU_NODE:-}"
DATA_DIR="${REDROID_DATA_DIR:-}"
ARM_BRIDGE="${REDROID_ARM_BRIDGE:-auto}"
FPS="${REDROID_FPS:-60}"
WAIT_TIMEOUT="${REDROID_WAIT_TIMEOUT:-60}"
SKIP_KERNEL_CHECK="${REDROID_SKIP_KERNEL_CHECK:-0}"
LOG_TAIL="${REDROID_LOG_TAIL:-100}"

PULL_ALWAYS=0
WAIT_BOOT=1
APK_PATH=""
COMMAND="help"

die() {
  echo "[error] $*" >&2
  exit 1
}

usage() {
  cat <<'USAGE_EOF'
用法: redroid_setup.sh <subcommand> [options]

子命令:
  start              创建并启动 Redroid 容器（固定 1280x720 16:9，支持 host/guest GPU 模式）
  stop               停止并移除当前容器（/data 数据目录保留）
  status             查看容器、/dev/dri 与 ADB 状态
  logs               跟随查看容器日志（Ctrl+C 退出）
  install-apk <apk>  通过 ADB 安装 APK（如明日方舟国服官服包）
  scrcpy             启动 scrcpy 窗口（需 Ubuntu 已安装 scrcpy）
  check-kernel       仅检查 binder/ashmem 内核模块支持
  help               显示本帮助

常用选项（可配合子命令使用；CLI 参数优先于环境变量）:
  --name <name>             容器名（默认 $REDROID_CONTAINER 或 redroid-main）
  --port <port>             宿主机 ADB 端口，映射至容器 5555（默认 $REDROID_ADB_HOST_PORT 或 5555）
  --data-dir <dir>          Redroid /data 持久化目录（默认 $REDROID_DATA_DIR 或 ~/redroid-data/<name>）
  --image <image>           Docker 镜像（默认 $REDROID_IMAGE 或 erstt/redroid:12.0.0_ndk_ChromeOS）
  --gpu-mode <host|guest>   GPU 渲染模式（默认 host；兼容性回退用 guest）
  --gpu-node <path>         宿主机 DRI 渲染节点（默认 /dev/dri/renderD128 或首个 renderD*）
  --arm-bridge <mode>       ARM 转译方式: auto|ndk|houdini|off（默认 auto，按镜像名自动识别）
  --wait-timeout <sec>      等待 ADB boot_completed 的超时秒数（默认 $REDROID_WAIT_TIMEOUT 或 60）
  --skip-kernel-check       start 时跳过 binder 内核检查（不推荐）
  --pull                    start 时强制重新拉取镜像
  --no-wait                 start 后不等待 ADB boot_completed
  --tail <n>                logs 显示的行数（默认 $REDROID_LOG_TAIL 或 100）

环境变量覆盖示例:
  # 指定 ARM64 转译镜像（libndk 或 libhoudini）
  REDROID_IMAGE=ghcr.io/codysk/redroid:13_ndk ./scripts/ubuntu/redroid_setup.sh start

多实例示例（为后续多开/联机预留）:
  REDROID_CONTAINER=redroid-2 REDROID_ADB_HOST_PORT=5556 REDROID_DATA_DIR="$HOME/redroid-data/redroid-2" \
    ./scripts/ubuntu/redroid_setup.sh start
USAGE_EOF
}

require_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    die "未找到 docker。请先安装 Docker Engine（Ubuntu），并确保当前用户在 docker 组: sudo usermod -aG docker \$USER"
  fi
  if ! docker info >/dev/null 2>&1; then
    die "无法访问 Docker daemon。请确认 docker 服务已启动（sudo systemctl enable --now docker）且当前用户有权限（sudo usermod -aG docker \$USER 后重新登录）。"
  fi
}

require_adb() {
  if ! command -v "$ADB_BIN" >/dev/null 2>&1; then
    die "未找到 adb（${ADB_BIN}）。Ubuntu 请先安装: sudo apt-get install -y adb"
  fi
}

adb_serial() {
  local host="$ADB_BIND_ADDR"
  if [[ "$host" == "0.0.0.0" || "$host" == "::" ]]; then
    host="127.0.0.1"
  fi
  printf '%s:%s' "$host" "$ADB_PORT"
}

print_adb_hint() {
  echo "[info] ADB 连接命令: ${ADB_BIN} connect $(adb_serial)"
  echo "[info] 下一步: ./scripts/ubuntu/redroid_setup.sh install-apk /path/to/arknights-official.apk 或 scrcpy"
}

parse_args() {
  COMMAND="${1:-help}"
  shift || true

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --name)
        [[ $# -ge 2 ]] || die "参数 --name 需要一个值"
        CONTAINER="$2"; shift 2 ;;
      --name=*)
        CONTAINER="${1#*=}"; shift ;;
      --port)
        [[ $# -ge 2 ]] || die "参数 --port 需要一个值"
        ADB_PORT="$2"; shift 2 ;;
      --port=*)
        ADB_PORT="${1#*=}"; shift ;;
      --data-dir)
        [[ $# -ge 2 ]] || die "参数 --data-dir 需要一个值"
        DATA_DIR="$2"; shift 2 ;;
      --data-dir=*)
        DATA_DIR="${1#*=}"; shift ;;
      --image)
        [[ $# -ge 2 ]] || die "参数 --image 需要一个值"
        IMAGE="$2"; shift 2 ;;
      --image=*)
        IMAGE="${1#*=}"; shift ;;
      --gpu-mode)
        [[ $# -ge 2 ]] || die "参数 --gpu-mode 需要一个值（host|guest）"
        GPU_MODE="$2"; shift 2 ;;
      --gpu-mode=*)
        GPU_MODE="${1#*=}"; shift ;;
      --gpu-node)
        [[ $# -ge 2 ]] || die "参数 --gpu-node 需要一个值"
        GPU_NODE="$2"; shift 2 ;;
      --gpu-node=*)
        GPU_NODE="${1#*=}"; shift ;;
      --arm-bridge)
        [[ $# -ge 2 ]] || die "参数 --arm-bridge 需要一个值（auto|ndk|houdini|off）"
        ARM_BRIDGE="$2"; shift 2 ;;
      --arm-bridge=*)
        ARM_BRIDGE="${1#*=}"; shift ;;
      --wait-timeout)
        [[ $# -ge 2 ]] || die "参数 --wait-timeout 需要一个值"
        WAIT_TIMEOUT="$2"; shift 2 ;;
      --wait-timeout=*)
        WAIT_TIMEOUT="${1#*=}"; shift ;;
      --tail)
        [[ $# -ge 2 ]] || die "参数 --tail 需要一个值"
        LOG_TAIL="$2"; shift 2 ;;
      --tail=*)
        LOG_TAIL="${1#*=}"; shift ;;
      --skip-kernel-check)
        SKIP_KERNEL_CHECK=1; shift ;;
      --pull)
        PULL_ALWAYS=1; shift ;;
      --no-wait)
        WAIT_BOOT=0; shift ;;
      -h|--help)
        COMMAND="help"; shift ;;
      --)
        shift
        if [[ $# -gt 0 ]]; then
          APK_PATH="$1"
          shift
          if [[ $# -gt 0 ]]; then
            die "存在多余位置参数: $*"
          fi
        fi ;;
      -*)
        die "未知选项: $1（运行 $0 help 查看用法）" ;;
      *)
        if [[ -n "$APK_PATH" ]]; then
          die "存在多余位置参数: $1（install-apk 仅接收一个 APK 路径）"
        fi
        APK_PATH="$1"; shift ;;
    esac
  done

  [[ -n "$CONTAINER" ]] || die "容器名不能为空"
  [[ "$CONTAINER" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || die "非法容器名: ${CONTAINER}"
  [[ "$ADB_PORT" =~ ^[0-9]+$ ]] || die "ADB 端口必须是数字: ${ADB_PORT}"
  if (( 10#$ADB_PORT < 1 || 10#$ADB_PORT > 65535 )); then
    die "ADB 端口超出范围 (1-65535): ${ADB_PORT}"
  fi

  if [[ -z "$DATA_DIR" ]]; then
    DATA_DIR="$HOME/redroid-data/$CONTAINER"
  fi
}

resolve_gpu_and_arm() {
  if [[ -z "$GPU_NODE" ]]; then
    if [[ -e /dev/dri/renderD128 ]]; then
      GPU_NODE="/dev/dri/renderD128"
    else
      local node
      for node in /dev/dri/renderD*; do
        if [[ -e "$node" ]]; then
          GPU_NODE="$node"
          break
        fi
      done
      if [[ -z "$GPU_NODE" ]]; then
        GPU_NODE="/dev/dri/renderD128"
      fi
    fi
  fi

  if [[ "$ARM_BRIDGE" == "auto" ]]; then
    shopt -s nocasematch
    if [[ "$IMAGE" == *houdini* ]]; then
      ARM_BRIDGE="houdini"
    elif [[ "$IMAGE" == *ndk* ]]; then
      ARM_BRIDGE="ndk"
    else
      ARM_BRIDGE="off"
    fi
    shopt -u nocasematch
  fi
}

validate_config() {
  case "$GPU_MODE" in
    host|guest) ;;
    *) die "--gpu-mode 仅支持 host 或 guest，当前: ${GPU_MODE}" ;;
  esac

  case "$ARM_BRIDGE" in
    ndk|houdini|off) ;;
    *) die "--arm-bridge 仅支持 auto|ndk|houdini|off，当前: ${ARM_BRIDGE}" ;;
  esac

  [[ "$WAIT_TIMEOUT" =~ ^[0-9]+$ ]] || die "--wait-timeout 必须是非负整数秒: ${WAIT_TIMEOUT}"
  [[ "$LOG_TAIL" =~ ^[0-9]+$ ]] || die "--tail 必须是整数行数: ${LOG_TAIL}"
}

check_kernel_support() {
  echo "[kernel] 检查 binder / ashmem 内核支持..."
  local binder_ok=0
  local ashmem_ok=0

  if grep -qw binder /proc/filesystems 2>/dev/null || [[ -e /dev/binderfs ]]; then
    binder_ok=1
    echo "[kernel] OK: 检测到 binderfs（/proc/filesystems 含 binder）"
  else
    echo "[kernel] 未检测到 binderfs！Redroid 容器依赖内核 Android Binder 支持。"
    echo "[kernel] Ubuntu 排查与修复步骤:"
    echo "  1) 安装与当前内核匹配的额外模块包: sudo apt-get update && sudo apt-get install -y linux-modules-extra-\$(uname -r)"
    echo "  2) 加载模块: sudo modprobe binder_linux devices=\"binder,hwbinder,vndbinder\""
    echo "  3) 确认: grep binder /proc/filesystems   # 期望看到: nodev binder"
    echo "  4) 若 modprobe 提示找不到 binder_linux，说明当前通用内核未提供 CONFIG_ANDROID_BINDER_IPC，"
    echo "     需要安装 binder_linux DKMS 驱动或切换到启用 binderfs 的内核。"
    echo "  5) 完成后重试 start；仅在明确排障时才建议加 --skip-kernel-check。"
  fi

  if grep -qw ashmem /proc/misc 2>/dev/null || lsmod 2>/dev/null | grep -qw ashmem_linux; then
    ashmem_ok=1
    echo "[kernel] OK: 检测到 ashmem"
  else
    echo "[kernel] 提示: 未检测到 ashmem_linux；脚本已默认传递 androidboot.use_memfd=true（Redroid 12+ 推荐使用 memfd，通常可正常工作）。"
    echo "[kernel] 如需传统 ashmem: sudo modprobe ashmem_linux（较新 Ubuntu 内核可能已不再提供该模块，优先使用 memfd 即可）。"
  fi

  if [[ "$binder_ok" -eq 0 ]]; then
    die "缺少 binderfs 支持，无法启动 Redroid。请按上方步骤处理后重试。"
  fi
  echo "[kernel] 检查通过 (binder=${binder_ok}, ashmem=${ashmem_ok}, use_memfd=true)"
}

wait_for_boot() {
  require_adb
  local serial deadline now state boot wm_size
  serial="$(adb_serial)"
  deadline=$(( $(date +%s) + WAIT_TIMEOUT ))
  echo "[adb] 等待 Redroid 启动并就绪（最长 ${WAIT_TIMEOUT}s）: ${serial}"
  while true; do
    "$ADB_BIN" connect "$serial" >/dev/null 2>&1 || true
    state="$("$ADB_BIN" -s "$serial" get-state 2>/dev/null || true)"
    boot="$("$ADB_BIN" -s "$serial" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
    if [[ "$state" == "device" && "$boot" == "1" ]]; then
      wm_size="$("$ADB_BIN" -s "$serial" shell wm size 2>/dev/null | tr -d '\r' || true)"
      echo "[adb] Redroid 已就绪: ${serial} (${wm_size:-wm size unknown})"
      return 0
    fi
    now="$(date +%s)"
    if (( now >= deadline )); then
      echo "[adb][warn] 等待超时（state=${state:-none}, boot_completed=${boot:-unset}）"
      return 1
    fi
    sleep 2
  done
}

start_container() {
  require_docker

  if [[ "$SKIP_KERNEL_CHECK" -eq 0 ]]; then
    check_kernel_support
  else
    echo "[kernel] 已按 --skip-kernel-check 跳过内核支持检查"
  fi

  if [[ "$GPU_MODE" == "host" ]]; then
    if [[ ! -d /dev/dri ]]; then
      die "GPU_MODE=host 需要 AMD Mesa /dev/dri 硬件渲染节点，但当前未发现 /dev/dri。请检查 amdgpu 驱动与 ls /dev/dri；或使用 --gpu-mode guest 回退软件渲染。"
    fi
    if [[ ! -c "$GPU_NODE" ]]; then
      die "GPU_NODE=${GPU_NODE} 不存在或不是字符设备。请执行 ls -l /dev/dri 并用 --gpu-node 指定节点（例如 /dev/dri/renderD129）；或使用 --gpu-mode guest 回退。"
    fi
  else
    echo "[gpu] GPU_MODE=guest（软件渲染回退），本模式不挂载 /dev/dri 设备；性能会低于 host 模式。"
  fi

  if [[ "$ARM_BRIDGE" == "off" ]]; then
    echo "[arm] 未启用 ARM 转译（--arm-bridge=off）。"
    if [[ "$(uname -m)" == "x86_64" ]]; then
      echo "[arm][warn] x86_64 宿主机运行 ARM64 架构的明日方舟官服 APK 需要 libndk/libhoudini 镜像，可用 REDROID_IMAGE 或 --image 覆写。"
    fi
  else
    echo "[arm] 启用 ARM64 转译方式: ${ARM_BRIDGE}（镜像: ${IMAGE}）"
  fi

  mkdir -p "$DATA_DIR"

  if docker ps --format '{{.Names}}' | grep -Fxq "$CONTAINER"; then
    echo "[start] 容器 ${CONTAINER} 已在运行（如需变更 GPU 模式/端口/镜像，请先执行 stop 再 start）。"
    if [[ "$WAIT_BOOT" -eq 1 ]]; then
      if ! wait_for_boot; then
        echo "[start][warn] 容器已运行，但 ADB 尚未就绪；请稍后运行 status 或 logs 排查。"
      fi
    fi
    print_adb_hint
    return 0
  fi

  if docker ps -a --format '{{.Names}}' | grep -Fxq "$CONTAINER"; then
    echo "[start] 清理同名遗留容器 ${CONTAINER}（数据目录 ${DATA_DIR} 保留）..."
    docker rm -f "$CONTAINER" >/dev/null
  fi

  if [[ "$PULL_ALWAYS" -eq 1 ]] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "[start] 拉取镜像: ${IMAGE}"
    docker pull "$IMAGE"
  fi

  local docker_args
  docker_args=(
    -d
    --name "$CONTAINER"
    --privileged
    --restart unless-stopped
    -p "${ADB_BIND_ADDR}:${ADB_PORT}:5555"
    -v "${DATA_DIR}:/data"
  )
  if [[ "$GPU_MODE" == "host" ]]; then
    docker_args+=(--device /dev/dri:/dev/dri)
  fi

  # 强制固定 1280x720 (16:9) + DPI 240；use_memfd=true 兼容缺少 ashmem_linux 的现代内核。
  local boot_args
  boot_args=(
    "androidboot.redroid_width=1280"
    "androidboot.redroid_height=720"
    "androidboot.redroid_dpi=240"
    "androidboot.redroid_fps=${FPS}"
    "androidboot.use_memfd=true"
    "androidboot.redroid_virtual_wifi=1"
    "androidboot.redroid_gpu_mode=${GPU_MODE}"
  )
  if [[ "$GPU_MODE" == "host" ]]; then
    boot_args+=("androidboot.redroid_gpu_node=${GPU_NODE}")
  fi

  case "$ARM_BRIDGE" in
    ndk)
      boot_args+=(
        "ro.product.cpu.abilist=x86_64,arm64-v8a,x86,armeabi-v7a,armeabi"
        "ro.product.cpu.abilist64=x86_64,arm64-v8a"
        "ro.product.cpu.abilist32=x86,armeabi-v7a"
        "ro.dalvik.vm.isa.arm=x86"
        "ro.dalvik.vm.isa.arm64=x86_64"
        "ro.enable.native.bridge.exec=1"
        "ro.enable.native.bridge.exec64=1"
        "ro.dalvik.vm.native.bridge=libndk_translation.so"
      )
      ;;
    houdini)
      boot_args+=(
        "ro.product.cpu.abilist=x86_64,arm64-v8a,x86,armeabi-v7a,armeabi"
        "ro.product.cpu.abilist64=x86_64,arm64-v8a"
        "ro.product.cpu.abilist32=x86,armeabi-v7a"
        "ro.dalvik.vm.isa.arm=x86"
        "ro.dalvik.vm.isa.arm64=x86_64"
        "ro.enable.native.bridge.exec=1"
        "ro.enable.native.bridge.exec64=1"
        "ro.dalvik.vm.native.bridge=libhoudini.so"
      )
      ;;
  esac

  echo "[start] 启动 Redroid 容器 ${CONTAINER}（1280x720 16:9, GPU=${GPU_MODE}, ADB=${ADB_BIND_ADDR}:${ADB_PORT}->5555）..."
  docker run "${docker_args[@]}" "$IMAGE" "${boot_args[@]}"

  if [[ "$WAIT_BOOT" -eq 1 ]]; then
    if ! wait_for_boot; then
      echo "[start][warn] 容器已启动，但 ${WAIT_TIMEOUT}s 内 ADB 未就绪；请查看 logs 或稍后运行 status。"
    fi
  else
    echo "[start] 已跳过等待启动（--no-wait）。"
  fi

  print_adb_hint
}

stop_container() {
  require_docker
  local serial
  serial="$(adb_serial)"
  if command -v "$ADB_BIN" >/dev/null 2>&1; then
    "$ADB_BIN" disconnect "$serial" >/dev/null 2>&1 || true
  fi
  if docker inspect "$CONTAINER" >/dev/null 2>&1; then
    echo "[stop] 停止并移除容器 ${CONTAINER}（/data 数据保留在 ${DATA_DIR}）..."
    docker stop -t 10 "$CONTAINER" >/dev/null || true
    docker rm "$CONTAINER" >/dev/null || true
    echo "[stop] 已停止。"
  else
    echo "[stop] 容器 ${CONTAINER} 不存在，无需停止。"
  fi
}

show_status() {
  echo "=== Redroid 状态 ==="
  echo "容器名:     ${CONTAINER}"
  echo "镜像:       ${IMAGE}"
  echo "ADB 地址:   $(adb_serial)  (宿主机 ${ADB_BIND_ADDR}:${ADB_PORT} -> 容器 5555)"
  echo "GPU 模式:   ${GPU_MODE} (节点 ${GPU_NODE})"
  echo "ARM 转译:   ${ARM_BRIDGE}"
  echo "数据目录:   ${DATA_DIR}"
  echo ""

  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    if docker inspect "$CONTAINER" >/dev/null 2>&1; then
      docker ps -a --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}' --filter "name=^/${CONTAINER}$"
      echo "--- 关键启动参数 ---"
      docker inspect --format '{{range .Args}}{{println .}}{{end}}' "$CONTAINER" \
        | grep -E 'redroid_width|redroid_height|redroid_dpi|redroid_gpu|native\.bridge|abilist' || true
    else
      echo "[docker] 未找到容器 ${CONTAINER}"
    fi
  else
    echo "[docker] docker 不可用或当前用户无权限"
  fi

  echo "--- /dev/dri ---"
  if [[ -d /dev/dri ]]; then
    ls -l /dev/dri
  else
    echo "(未发现 /dev/dri)"
  fi

  echo "--- ADB ---"
  if command -v "$ADB_BIN" >/dev/null 2>&1; then
    "$ADB_BIN" devices -l 2>/dev/null || true
    local serial
    serial="$(adb_serial)"
    if "$ADB_BIN" -s "$serial" get-state >/dev/null 2>&1; then
      echo "wm size: $("$ADB_BIN" -s "$serial" shell wm size 2>/dev/null | tr -d '\r' || true)"
      echo "boot_completed: $("$ADB_BIN" -s "$serial" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
    fi
  else
    echo "[adb] 未找到 ${ADB_BIN}"
  fi
}

show_logs() {
  require_docker
  if ! docker inspect "$CONTAINER" >/dev/null 2>&1; then
    die "容器 ${CONTAINER} 不存在。请先执行 start。"
  fi
  echo "[logs] 跟随容器 ${CONTAINER} 最近 ${LOG_TAIL} 行日志（Ctrl+C 退出）..."
  docker logs --tail "$LOG_TAIL" -f "$CONTAINER"
}

install_apk() {
  if [[ -z "$APK_PATH" ]]; then
    die "用法: $0 install-apk <path.apk> [--name ...] [--port ...]"
  fi
  if [[ ! -f "$APK_PATH" ]]; then
    die "APK 文件不存在: ${APK_PATH}"
  fi
  if ! wait_for_boot; then
    die "ADB 设备未就绪，无法安装 APK。请检查容器是否已启动或运行 logs 排查。"
  fi
  local serial
  serial="$(adb_serial)"
  echo "[apk] 正在安装 ${APK_PATH} -> ${serial} ..."
  "$ADB_BIN" -s "$serial" install -r -g "$APK_PATH"
  echo "[apk] 安装完成。"
  echo "[info] 国服官服包名通常为 com.hypergryph.arknights；可用以下命令启动，或直接用 scrcpy 点击图标："
  echo "       ${ADB_BIN} -s ${serial} shell monkey -p com.hypergryph.arknights 1"
}

launch_scrcpy() {
  require_adb
  if ! command -v scrcpy >/dev/null 2>&1; then
    die "未安装 scrcpy。Ubuntu 可执行: sudo apt-get install -y scrcpy"
  fi
  local serial
  serial="$(adb_serial)"
  "$ADB_BIN" connect "$serial" >/dev/null 2>&1 || true
  echo "[scrcpy] 启动 scrcpy -s ${serial} --max-size=1280 ..."
  exec scrcpy -s "$serial" --max-size=1280
}

main() {
  parse_args "$@"

  case "$COMMAND" in
    help|-h|--help)
      usage
      return 0
      ;;
  esac

  resolve_gpu_and_arm
  validate_config

  case "$COMMAND" in
    start)         start_container ;;
    stop)          stop_container ;;
    status)        show_status ;;
    logs)          show_logs ;;
    install-apk)   install_apk ;;
    scrcpy)        launch_scrcpy ;;
    check-kernel)  check_kernel_support ;;
    *)
      usage
      die "未知子命令: ${COMMAND}"
      ;;
  esac
}

main "$@"
