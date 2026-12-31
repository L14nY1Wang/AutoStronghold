# AutoStronghold 架构设计文档

> 目标：构建面向《明日方舟》国服官服「卫戍协议·规程」（Stronghold Protocol）的高胜率实验型策略 AI 框架。  
> 阶段 1 聚焦**单人模式最高难度 + 隐秘核心**高胜率通关；阶段 2 扩展至**联机模式**协同作战。

---

## 1. 核心设计原则

1. **感知与决策彻底解耦**：不走低样本效率的纯像素端到端 RL。将游戏画面解析为结构化状态 `GameState`，策略网络只消费低维实体/拓扑特征并输出语义动作。
2. **复用成熟开源生态，不重复造轮子**：
   - **ADB 抓屏 / 触控注入 / 基础图像能力**：优先复用 **[MaaFramework](https://github.com/MaaXYZ/MaaFramework)**（`maafw` Python SDK，内置 MaaTouch / minitouch / screencap / 模板匹配与流水线）。
   - **轻量 OCR**：优先复用 `rapidocr-onnxruntime`（或 MaaFramework 内置 OCR）。
   - **RL 算法与环境接口**：采用标准 `Gymnasium` 接口，训练端复用 `PyTorch` + `sb3-contrib`（`MaskablePPO`）或 `CleanRL` 风格轻量训练循环。
   - **静态游戏数据**：直接同步 PRTS 官方静态托管的国服原版解包表（`torappu.prts.wiki/gamedata/latest/excel/`）与 PRTS Wiki 规则文档，保证 100% 精确数值，避免手填维护成本。
3. **单机闭环推理（RX 6750 GRE 12GB）**：最终部署模型为紧凑型专用结构化网络（~15M–30M 参数，显存 <500MB，推理 <10ms/步），可在 Ubuntu 主机上与安卓模拟器并存，甚至支持多开实例并行采集与评测。
4. **原生预留联机扩展位**：`GameState` Schema 与实体编码器自 Day 1 起预留 `allies`（队友状态摘要与共享事件）字段，避免 Phase 2 联机扩展时重构数据格式与网络主干。

---

## 2. 三机硬件分工

| 硬件节点 | 核心职责 | 关键约束与选型 |
| :--- | :--- | :--- |
| **RX 6750 GRE 12GB (Ubuntu)** | 运行端 & 真机采样节点：安卓模拟器、轻量感知、动作执行、最终策略网络 + 轻量 MCTS 本地推理 | 推荐 **Redroid (Docker) + AMD Mesa 硬件加速**（首选，支持无头/固定 1280×720 分辨率/多开）或 **Waydroid**（备选）。推理优先 ONNX Runtime / PyTorch ROCm（Navi 22 设 `HSA_OVERRIDE_GFX_VERSION=10.3.0`）。 |
| **RTX PRO 6000 96GB** | 离线训练中心：神经战斗评估器集成训练、万倍速混合环境 Maskable PPO / MCTS 大规模训练 | 吞吐不受真机帧率限制，可并发数百个离线休整期模拟环境，支撑多轮 Dyna Sim2Real 闭环迭代。 |
| **M5 24GB Mac** | 开发主控端：代码开发、离线规则模拟器调试、PRTS 数据同步、训练曲线与对局复盘看板 | 使用 `uv` + Python 3.12 统一依赖与单测，可本地运行轻量策略与模拟器单元测试。 |

---

## 3. 系统模块架构

```text
┌──────────────────────────────────────────────────────────────────────────┐
│                     6750 GRE Ubuntu 运行与采集端                           │
│                                                                          │
│  [Redroid / Waydroid (1280×720)]                                         │
│         │ 抓屏 (MaaFramework)                  ▲ 触控手势 (MaaTouch)      │
│         ▼                                      │                         │
│  [Perception: StateParser]            [Env: MaaActionExecutor]           │
│   - 固定 ROI 裁切                       - 语义动作 → 点击/拖拽/拉朝向       │
│   - 干员/装备图标特征检索                - 操作后视觉状态校验                │
│   - RapidOCR 数字识别                           ▲                         │
│         │                                      │ 合法语义动作              │
│         ▼                                      │                         │
│  [GameState (Pydantic JSON)] ──► [Policy (Heuristic / Entity-Transformer  │
│         │                         + ActionMask + 可选 MCTS)]              │
│         └───────────────► 战报轨迹 TrajectoryLog (.jsonl) ──────────────┐ │
└─────────────────────────────────────────────────────────────────────────┼┘
                                                                          │ 回流真机战报
                                                                          ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                        RTX PRO 6000 离线训练端                            │
│                                                                          │
│  1. [Neural Combat Ensemble (3~5 模型)]                                  │
│     输入: (棋盘站位+朝向+装备+盟约+策略+波次/Boss/隐秘核心)                 │
│     输出: 胜率 + ΔLP 分布 + 集成不确定度方差 (Ensemble Variance)           │
│                                                                          │
│  2. [Hybrid Offline Simulator (Gymnasium)]                               │
│     精确休整期规则引擎 (PRTS 官方表驱动) + Neural Combat Ensemble          │
│     * 对高方差未知阵容施加保守不确定度惩罚 (Conservative Dyna-RL)           │
│                                                                          │
│  3. [Maskable PPO / MCTS Policy Trainer] ──► 导出轻量权重/ONNX 回流运行端 │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## 4. 核心数据结构与模型设计（形态 A）

### 4.1 统一状态表示 `GameState`（`src/autostronghold/schema/state.py`）
以官方 `act3autochess / V3_1_1` 常数与 ID 为准：
- **全局态 `GlobalState`**：模式 ID（如 `mode_single_8` / 最高规程）、回合数、当前阶段（`STRATEGY_PICK` / `PREP` / `TRIPLE_REWARD` / `CRISIS_CHOICE` / `BATTLE` / `RESULT`）、当前 LP / 最大 LP、资金、商店等级（1–6）、升本费用、当前部署数/上限（8）、已选策略及指令冷却、隐秘核心/险境状态、下波敌人与 Boss 预览。
- **商店 `shop`**：干员卡槽 + 装备卡槽 + 锁定/已购标记。
- **整备区 `bench`（上限 10）** 与 **装备库 `inventory`（上限 5）**：干员 ID、是否精锐（3 合 1）、所属大小盟约、合成进度（1/3、2/3）、装备进阶态（2 合 1）。
- **战场 `board`**：所有格子的坐标、地块类型（地面/高台/阻隔工事/射击台）与已部署干员（含**朝向 `UP/DOWN/LEFT/RIGHT`**、携带装备槽位、特质叠加层数、召唤物归属）。
- **盟约 `synergies`**：所有已激活/未激活的核心盟约与附加盟约的在场不同干员数、当前固定/临时层数。
- **联机扩展 `allies`**：预留队友状态列表（队友 LP、活跃盟约、关键干员、共享/协作事件），单人模式为空。

### 4.2 语义动作空间与合法掩码（`src/autostronghold/schema/action.py`）
策略网络仅在**合法动作集合**上采样：
- `BUY_OPERATOR(shop_slot)` / `BUY_EQUIP(equip_slot)`
- `REFRESH_SHOP()` / `UPGRADE_SHOP()` / `TOGGLE_FREEZE()`
- `SELL_UNIT(unit_uid)` / `SELL_EQUIP(equip_uid)`
- `DEPLOY_OR_MOVE(unit_uid, tile_id, direction)` / `RETREAT_UNIT(unit_uid)`
- `EQUIP_ITEM(equip_uid, target_unit_uid)`
- `USE_STRATEGY_CMD(target_unit_uid?, tile_id?)`
- `PICK_OPTION(option_idx)`（初始策略轮选 / 三合一升阶选卡 / 第 6、9 回合机变悬赏与补给选择）
- `END_PREP()`

### 4.3 形态 A 策略网络与神经战斗模型
1. **Entity-Centric Transformer Policy (`src/autostronghold/policy/neural.py`)**
   - 将棋盘格、战场干员（含坐标/朝向/邻接位置编码）、备战干员、商店卡、装备、盟约编码为统一维度实体 Token（$d_{\text{model}} = 256$，4–6 层 Transformer，总参数量 ~15M–30M）。
   - **分解式 Pointer Policy Head**：先预测 `action_type`，再基于 Cross-Attention 指针头选择实体参数（干员/格子/朝向/装备），天然支持变长实体与 Action Masking。
   - **推理端增强（Phase 3）**：由于单步前向 <10ms，休整期可在 6750 GRE 上对关键回合（如 D 牌转型、升本抉择、Boss 前站位调整）叠加轻量 MCTS 前瞻搜索。
2. **Neural Combat Ensemble (`src/autostronghold/combat_model/ensemble.py`)**
   - 3–5 个独立初始化的 Set-Transformer / GNN 战斗预测网络。
   - 预测输出：无漏怪概率 $p_{\text{perfect}}$ + 离散掉血分布 $P(\Delta \text{LP})$ + 集成预测方差 $\sigma^2$。
   - **防钻模拟器空子（Conservative Sim2Real）**：在虚拟环境训练 RL 时使用保守奖励 $r_{\text{sim}} = \hat{r} - \lambda \cdot \sigma$；同时优先将高方差阵容送回 6750 GRE 真机实测，以真实战报微调 Ensemble，闭环消除 Sim2Real 偏差。

---

## 5. 分阶段里程碑

| 阶段 | 重点任务 | 验收指标 |
| :--- | :--- | :--- |
| **Phase 0（当前）** | PRTS 官方数据抓取与清洗、架构文档、核心 Schema/Env/Policy 接口、Ubuntu Redroid + MaaFramework 验证 | 静态知识库 100% 自动同步；模拟器能稳定截屏与执行拖拽/拉朝向；状态解析准确率 >99%。 |
| **Phase 1：启发式冷启动** | 规则启发式 Bot（`HeuristicPolicy`）+ 自动重开/异常恢复，在 6750 GRE 上无人值守挂机采样 | 收集 500–1,000 局（5,000–10,000 波次）结构化战报，验证整套真机闭环零人工干预。 |
| **Phase 2：离线模拟器 + RL** | 完成精确休整期规则引擎 + Neural Combat Ensemble + PRO 6000 上 Maskable PPO 训练 | 战斗模型掉血预测 MAE 收敛；策略在标准难度真机胜率大幅超越启发式基线。 |
| **Phase 3：最高难度 & 隐秘核心** | 课程学习（规程 1→最高级）+ 隐秘核心触发专项奖励 + 推理端轻量 MCTS + 多轮 Sim2Real 回流校准 | 单人最高难度 + 隐秘核心达成高胜率稳定通关。 |
| **Phase 4：联机扩展** | 激活 `allies` 特征与协同头 + Redroid 本地多开同房多智能体训练（MAPPO） | 稳定适配国服联机高难度协同通关。 |

---

## 6. 仓库目录规划

```text
AutoStronghold/
├── docs/
│   ├── architecture.md             # 本架构设计文档
│   └── open_source_survey.md       # 开源模拟器、RL 与自动化生态调研报告
├── configs/default.yaml            # 环境/感知/训练默认配置
├── data/
│   ├── raw/                        # PRTS 原始缓存（.gitignore 忽略）
│   ├── assets/                     # 干员/盟约/装备静态 PNG 图标（.gitignore 忽略）
│   └── processed/                  # 清洗后的结构化卫戍协议知识库、Wiki 文档与图标清单
├── scripts/ubuntu/                 # 6750 GRE Ubuntu Redroid 部署与 MaaFramework 验证/标定脚本
├── src/autostronghold/
│   ├── schema/                     # GameState / SemanticAction / KnowledgeBase
│   ├── env/                        # Gymnasium 兼容环境抽象 / MaaFramework 控制器 / 离线模拟器骨架
│   ├── perception/                 # 固定分辨率 ROI + 图标检索 + RapidOCR 解析骨架
│   ├── policy/                     # BasePolicy / HeuristicPolicy / EntityTransformerPolicy 骨架
│   ├── combat_model/               # Neural Combat Ensemble 骨架
│   └── tools/                      # PRTS 数据与静态图标抓取 CLI（fetch_prts / fetch_icons）
└── tests/                          # 单元测试
```
