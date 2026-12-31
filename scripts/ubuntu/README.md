# AutoStronghold Ubuntu 运行端部署与验证手册（RX 6750 GRE 12GB）

面向「明日方舟国服官服」卫戍协议·规程（Stronghold Protocol）的 Phase 0 运行端验证流程。  
目标硬件：**Ubuntu x86_64 + AMD RX 6750 GRE 12GB（amdgpu + Mesa RADV / RadeonSI）**。  
采用 **Redroid (Docker)** 提供无头固定 **1280×720 (16:9)** 安卓实例，使用 **MaaFramework (`maafw`) / MaaTouch** 完成抓屏与触控。

---

## 1. 环境准备与内核模块检查

### 1.1 基础软件（Ubuntu）

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-plugin adb scrcpy \
  linux-modules-extra-$(uname -r)
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"   # 重新登录终端后生效
```

> 若 `docker` 来自官方源（Docker Engine），也可使用 `docker-ce`；关键是对当前用户授予 docker 组权限。  
> 无需安装 NVIDIA Container Toolkit / nvidia runtime，本项目在 AMD 卡上使用 Linux `amdgpu` + Mesa 驱动与 `/dev/dri`。

### 1.2 Binder / ashmem 内核模块检查

Redroid 依赖 Android Binder（binderfs）内核支持。可先直接用脚本检查，或手动检查：

```bash
# 脚本内置检查（推荐）
bash scripts/ubuntu/redroid_setup.sh check-kernel

# 手动等价命令
grep binder /proc/filesystems          # 期望: nodev binder
lsmod | grep -E 'binder_linux|ashmem_linux'
grep ashmem /proc/misc                 # 若没有 ashmem，Redroid 12+ 使用 memfd 即可
```

若缺少 binder：

```bash
sudo modprobe binder_linux devices="binder,hwbinder,vndbinder"
sudo modprobe ashmem_linux || true
grep binder /proc/filesystems          # 再次确认: nodev binder
```

- 较新 Ubuntu 通用内核可能不再提供旧版 `ashmem_linux`，脚本已默认传递 `androidboot.use_memfd=true`，通常无需额外处理。
- 若 `modprobe binder_linux` 找不到模块，请确认已安装 `linux-modules-extra-$(uname -r)`；仍无则需安装 binderfs DKMS 驱动或切换内核。

### 1.3 检查 AMD GPU / `/dev/dri`

```bash
ls -l /dev/dri
# 期望看到 card0 以及 renderD128（或 renderD129 等 renderD* 节点）
# 可用以下命令确认 renderD* 对应 6750 GRE：
cat /sys/kernel/debug/dri/*/name 2>/dev/null || true
```

主机侧无需额外配置 ROCm 或 NVIDIA 驱动；Mesa（RADV/RadeonSI）随 Ubuntu `mesa-va-drivers` / 默认 Mesa 即可。  
Redroid 容器内部自带与 Android 匹配的 Mesa 运行库，**不要**将宿主机 `/usr/lib` 下的 Mesa `.so` 直接绑定挂载进容器（Bionic 与 glibc ABI 不兼容）。

---

## 2. 在仓库根目录同步 Python 运行依赖

在 Ubuntu 主机的仓库根目录执行（安装 `maafw`、`rapidocr-onnxruntime`、`onnxruntime`、OpenCV、Pillow）：

```bash
uv sync --extra runtime
```

> 如果尚未安装 `uv`：`curl -LsSf https://astral.sh/uv/install.sh | sh` 并重新打开终端。

**ROCm 备注（后续本地 ONNX/PyTorch 推理）**：

- RX 6750 GRE 12GB 为 RDNA2（Navi 22），使用 PyTorch/ROCm 或相关运行时推理时，官方 ROCm wheel 默认未覆盖 Navi 22，需设置：

  ```bash
  export HSA_OVERRIDE_GFX_VERSION=10.3.0
  ```

- 当前 `configs/default.yaml` 默认 `runtime.device: cpu`（轻量感知/策略网络 CPU 即可满足要求）；启用 ROCm 推理时再叠加该环境变量。

---

## 3. 启动 Redroid 容器（1280×720，AMD 硬件渲染）

`redroid_setup.sh` 已强制固定分辨率与 16:9 比例：

- `androidboot.redroid_width=1280`
- `androidboot.redroid_height=720`
- `androidboot.redroid_dpi=240`
- `androidboot.use_memfd=true`
- 默认 `androidboot.redroid_gpu_mode=host`，自动挂载 `/dev/dri` 并指向检测到的 `renderD*` 节点。

### 3.1 默认 ARM64 转译（libndk）启动

x86_64 宿主机运行 ARM64 架构的明日方舟官服 APK 必须使用带 ARM 转译层的 Redroid 镜像。默认镜像：

- `REDROID_IMAGE=erstt/redroid:12.0.0_ndk_ChromeOS`（`libndk_translation`）

```bash
# 启动（默认容器 redroid-main，ADB 127.0.0.1:5555）
bash scripts/ubuntu/redroid_setup.sh start

# 查看容器、/dev/dri 与 ADB 状态
bash scripts/ubuntu/redroid_setup.sh status

# 查看日志（排障用）
bash scripts/ubuntu/redroid_setup.sh logs
```

### 3.2 镜像与转译层选择 / 覆写

可通过 `REDROID_IMAGE` 环境变量或 `--image` 参数覆写镜像，脚本按镜像名自动识别 `libndk` / `libhoudini` 并写入对应的 ABI 与 Native Bridge 启动参数：

| 转译层 | 参考镜像 | 说明 |
| :--- | :--- | :--- |
| `libndk`（默认） | `erstt/redroid:12.0.0_ndk_ChromeOS` | Google NDK translation，兼容性/稳定性较好 |
| `libndk`（Android 13） | `ghcr.io/codysk/redroid:13_ndk` | 较新 Android 版本备选 |
| `libhoudini` | `erstt/redroid:12.0.0_houdini_WSA` | Intel Houdini 转译备选 |
| 无转译（仅 x86 测试） | `redroid/redroid:12.0.0_64only-latest` | 官方镜像不含 ARM 转译，不能直接运行官服 ARM APK |

```bash
# 覆写为 Android 13 NDK 镜像
REDROID_IMAGE=ghcr.io/codysk/redroid:13_ndk bash scripts/ubuntu/redroid_setup.sh start

# 或使用 libhoudini 镜像
REDROID_IMAGE=erstt/redroid:12.0.0_houdini_WSA bash scripts/ubuntu/redroid_setup.sh start
```

### 3.3 GPU 模式切换与兼容性回退

```bash
# 默认：AMD GPU 硬件渲染（host，挂载 /dev/dri 并使用 renderD128）
bash scripts/ubuntu/redroid_setup.sh stop
bash scripts/ubuntu/redroid_setup.sh start --gpu-mode host --gpu-node /dev/dri/renderD128

# 兼容性回退：guest 软件渲染（不挂载 /dev/dri；帧率会下降）
bash scripts/ubuntu/redroid_setup.sh stop
bash scripts/ubuntu/redroid_setup.sh start --gpu-mode guest
```

> 多 GPU 主机上，请用 `ls -l /dev/dri` 和 `/sys/kernel/debug/dri/*/name` 确认 6750 GRE 对应的 `renderD*`，并用 `--gpu-node` 指定。

### 3.4 多实例预留（后续多开 / 联机）

通过容器名、ADB 宿主机端口和数据目录区分实例：

```bash
REDROID_CONTAINER=redroid-2 \
REDROID_ADB_HOST_PORT=5556 \
REDROID_DATA_DIR="$HOME/redroid-data/redroid-2" \
  bash scripts/ubuntu/redroid_setup.sh start
```

---

## 4. 安装国服官服 APK 与可视化操作

安装 APK 时会自动 `adb connect` 并等待 `sys.boot_completed=1`：

```bash
# 将 /path/to/arknights-official.apk 替换为明日方舟国服官服 APK（包名通常 com.hypergryph.arknights）
bash scripts/ubuntu/redroid_setup.sh install-apk /path/to/arknights-official.apk

# 用 scrcpy 打开实时画面（可用于过期确认 / 手动进到卫戍协议界面）
bash scripts/ubuntu/redroid_setup.sh scrcpy
```

手动命令等价形式：

```bash
adb connect 127.0.0.1:5555
adb -s 127.0.0.1:5555 shell wm size        # 期望: Physical size: 1280x720
adb -s 127.0.0.1:5555 shell monkey -p com.hypergryph.arknights 1
```

> 多实例时请给脚本补 `--name redroid-2 --port 5556`，或在 `scrcpy` 中使用 `scrcpy -s 127.0.0.1:5556`。

---

## 5. 运行 MaaFramework 验证（`verify_maa.py`）

`scripts/ubuntu/verify_maa.py` 复用 `src/autostronghold/env/maa_controller.py` 中的 `MaaEmulatorController`（底层为 `maafw` 的 `AdbController` / MaaTouch / screencap），不重复实现 ADB 或 minitouch 协议。

### 5.1 `check` 模式：分辨率与截屏性能检查

```bash
uv run python scripts/ubuntu/verify_maa.py --mode check \
  --address 127.0.0.1:5555 \
  --iterations 5 \
  --sample-out data/screenshots/check_sample_1280x720.png
```

期望输出：5 次截屏耗时、平均延迟与估算 FPS，确认实际分辨率 `1280x720`（16:9），并将样本 PNG 保存至 `data/screenshots/check_sample_1280x720.png`。  
若非 1280×720，脚本以非零退出码失败，需先检查 `redroid_setup.sh status` 里的启动参数。

### 5.2 `gesture-test` 模式：MaaTouch 触控自测

在安全空白区域（默认屏幕顶部空白区 `(640, 36)` 点击、`(200, 36) -> (400, 36)` 滑动）做一次触控自测：

```bash
uv run python scripts/ubuntu/verify_maa.py --mode gesture-test \
  --address 127.0.0.1:5555
```

> 建议在游戏大厅或安全的空白界面运行；如需要改坐标，可传 `--tap-xy 640 36 --swipe 200 36 400 36`。  
> 若开启 scrcpy，可同步在窗口内观察是否出现点击/滑动反馈（也可在 Android 开发者选项开启「显示点按操作反馈」）。

### 5.3 `capture` 模式：交互式标定截图采集

打完一局（或若干局面）卫戍协议后，运行交互采集器按阶段抓取 1280×720 原始画面：

```bash
uv run python scripts/ubuntu/verify_maa.py --mode capture \
  --address 127.0.0.1:5555 \
  --calibration-dir data/screenshots/calibration
```

终端快捷键（输入后回车）：

| 快捷键 | 标签（label） | 说明 |
| :---: | :--- | :--- |
| `1` | `strategy_pick` | 初始策略 / 策略指令选择界面 |
| `2` | `prep` | 休整期（商店 / 整备 / 部署）界面 |
| `3` | `triple_reward` | 三合一升阶选卡界面 |
| `4` | `crisis_choice` | 机变悬赏 / 危机抉择界面 |
| `5` | `battle` | 战斗期界面 |
| `6` | `round_summary` | 回合结算 / 战报界面 |
| `7` | `hidden_core` | 隐秘核心 / 险境界面 |
| `8` | `lobby` | 大厅 / 主界面 |
| `q` | — | 退出采集 |

每次抓图会生成带序号的文件（如 `001_prep_20251231_163000.png`），并同步更新 `data/screenshots/calibration/index.json`（记录序号、标签、描述、文件名、宽高、采集时间、ADB 地址、截屏耗时等元数据；支持多次打开增量追加）。

采集完成后，把整个目录带回主控 Mac 仓库（`data/screenshots/` 在 `.gitignore` 中，可用 `tar`/`rsync` 复制）：

```bash
tar -czf autostronghold-calibration-screenshots.tar.gz data/screenshots/calibration
```

在主控端解压至 `data/screenshots/calibration/` 后，即可基于 `index.json` 与 1280×720 截图标定固定 ROI、检测模板与 RapidOCR 区域。

---

## 6. 常用运维与排障速查

```bash
# 停止容器（保留 /data 数据）
bash scripts/ubuntu/redroid_setup.sh stop

# 查看状态 / /dev/dri / ADB
bash scripts/ubuntu/redroid_setup.sh status

# 查看容器日志
bash scripts/ubuntu/redroid_setup.sh logs --tail 200
```

| 现象 | 排查方向 |
| :--- | :--- |
| `start` 提示缺少 binderfs | 按第 1.2 节安装 `linux-modules-extra-$(uname -r)` 并 `modprobe binder_linux devices="binder,hwbinder,vndbinder"` |
| `GPU_MODE=host` 报 `/dev/dri` 不存在/非字符设备 | 检查 `amdgpu` 驱动与 `ls -l /dev/dri`，必要时 `--gpu-node` 指定节点，或先 `--gpu-mode guest` 回退 |
| 安装 APK 报 `INSTALL_FAILED_NO_MATCHING_ABIS` 或闪退 | 确认使用 `libndk` / `libhoudini` 镜像（如 `erstt/redroid:12.0.0_ndk_ChromeOS`），不要用官方纯 x86 镜像 |
| ADB 未就绪 / 超时 | `redroid_setup.sh status`、`redroid_setup.sh logs` 查看 boot 日志；可加大 `--wait-timeout` |
| `check` 分辨率不是 1280×720 | 确认用本脚本启动且未手动改 wm size；`adb shell wm size` 应输出 `Physical size: 1280x720` |
| 运行 `verify_maa.py` 提示 `maafw` 未安装 | 在 Ubuntu 仓库根目录执行 `uv sync --extra runtime` |
