# AutoStronghold

面向《明日方舟》国服官服「卫戍协议·规程」（Stronghold Protocol）的高胜率策略 AI 实验项目。

- **架构思路**：结构化视觉感知（复用 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) + RapidOCR）+ 紧凑型实体策略网络（~15M–30M）+ 高速离线物理模拟器 / 神经战斗评估器 Sim2Real 闭环强化学习。
- **硬件分工**：
  - **RTX PRO 6000 (96GB)**：离线大规模 RL/MCTS 与神经战斗模型训练
  - **RX 6750 GRE (12GB, Ubuntu)**：Redroid 模拟器运行、视觉感知、触控执行与单机本地推理
  - **M5 Mac (24GB)**：主力开发、PRTS 数据同步与复盘分析
- **目标**：Phase 1 单人最高规程 + 隐秘核心高胜率通关；Phase 2 扩展至联机模式。

---

## 目录结构

```text
AutoStronghold/
├── configs/
│   └── default.yaml                # 赛季、运行端、启发式与训练默认配置
├── data/
│   ├── processed/                  # 清洗后的卫戍协议知识库、Wiki 规则与图标清单（入库）
│   ├── raw/                        # PRTS 原始大表缓存（.gitignore，命令可一键重建）
│   └── assets/                     # 干员/盟约/装备 PNG 图标库（.gitignore，命令可一键重建）
├── docs/
│   ├── architecture.md             # 系统架构与分阶段路线设计
│   └── open_source_survey.md       # 开源卫戍协议模拟器、RL 与自动化项目调研报告
├── scripts/
│   └── ubuntu/                     # 6750 GRE Ubuntu 运行端 Redroid 部署与 MaaFramework 标定脚本
├── src/autostronghold/
│   ├── schema/                     # GameState（预留 allies 联机字段）、SemanticAction 与 KnowledgeBase
│   ├── env/                        # StrongholdEnv 抽象、MaaEmulatorController 与离线模拟器骨架
│   ├── perception/                 # 1280×720 ROI + 图标检索 + RapidOCR 感知骨架
│   ├── policy/                     # BasePolicy、Phase 1 启发式 Bot 与形态 A Entity-Transformer 骨架
│   ├── combat_model/               # 神经战斗预测器 Ensemble 接口
│   └── tools/                      # PRTS 数据与图标同步 CLI（fetch_prts / fetch_icons）
├── tests/                          # 单元测试
├── pyproject.toml
└── uv.lock
```

---

## 快速开始

```bash
# 1. 创建环境并安装基础 + 开发依赖（推荐 uv）
uv sync --python 3.12 --extra dev

# 2. 同步 PRTS 最新《卫戍协议·规程》官方配置表与 Wiki 规则
uv run autostronghold-fetch

# 3. 下载干员/盟约/装备静态图标库至 data/assets/
uv run autostronghold-fetch-icons

# 4. 运行静态检查与单元测试
uv run ruff check src tests scripts/ubuntu
uv run pytest -v
```

### 按设备安装可选依赖

```bash
# RX 6750 GRE Ubuntu 运行端（MaaFramework + RapidOCR + ONNX Runtime）
uv sync --extra runtime
# 上机部署与标定截图步骤见 scripts/ubuntu/README.md

# RTX PRO 6000 训练端（PyTorch + Gymnasium + sb3-contrib）
uv sync --extra train
```

---

## 文档导航

- 架构与训练闭环设计：[docs/architecture.md](docs/architecture.md)
- 开源生态调研与复用建议：[docs/open_source_survey.md](docs/open_source_survey.md)
- Ubuntu 6750 GRE 部署与验证手册：[scripts/ubuntu/README.md](scripts/ubuntu/README.md)
