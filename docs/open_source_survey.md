# 《明日方舟》「卫戍协议」开源社区深度调研报告

> **调研日期**：2026-12-31  
> **调研目的**：全面核查 GitHub 与开源社区中与《明日方舟》「卫戍协议」（Stronghold Protocol / 盟约 / 规程 `act3autochess` / `V3_1_1`）相关的模拟器、规则引擎、强化学习（RL）实验、辅助侧栏与实机自动化项目，为 AutoStronghold 判断可直接复用的成熟轮子、许可证兼容边界及离线模拟器技术路线。  
> **核实方式**：全部结论均通过 GitHub REST API 元数据、原始仓库 `README` / `LICENSE` / `NOTICE` / 关键源码文件及社区搜索交叉核实，无凭空推测。

---

## 1. 调研总览

截至 2026-12-31，《明日方舟》卫戍协议玩法在 GitHub 上已经形成一个**非常成熟且高度活跃的同人生态**，且已从早期「卫戍协议：盟约」（`act1autochess` / `act2autochess`）快速迭代至最新「卫戍协议·规程 · 序列 I / 第三期下半」（`act3autochess@V3_1` / `V3_1_1`，乃至 `V3_1_2`）。

整个生态可划分为四大层：
1. **确定性物理战斗与整局模拟器（Rust / JS / C++）**：已有人完整复刻 30fps（首领战 20fps）逐帧寻路/索敌/技能/伤害/隐秘核心战斗引擎，单场 `sganggs` JS 约 `67.4 ms`，Rust 版提速 **13.3×–14.9×**，且已有针对实机「规程 20 / 终极模拟」敌人增益校准的 `SH_ENEMY_BUFFS` 与 6 个隐秘核心全测能力。
2. **RL 训练框架与实机/模拟推理模型**：包括 `Archettto/alpha-ark`（82★，规程 20 隐秘核心模拟胜率 98%+）、`Stardust-minus/Stronghold-RL`（20★，分层 RL + 纯 JS 推理 + 联机阶段）、`ArkStrongholdRL/ArkGuardRL-Core`（PyO3 Gymnasium 环境 + `LiveEngine`）、`CarlosDJY/garrison-rl`（规程 1–20 PPO）、`UnknownGlyph/GarrisonFarm`（实机采样 + PPO）。
3. **基于 MaaFramework 的实机自动化与全流程处理框架**：包括 `ArkStrongholdRL/ArkHarness`（V3_1_2 完整流水线 + 卡面分类 ONNX + 插件/适配器架构）、`Ancientea/MaaAutoReverse`（早期盟约倒转脚本）、`CuteFu/arknights-stronghold-protocol-toolkit`（MIT、MCP + Codex Skill + RapidOCR）。
4. **PC 侧栏 / 感知 / 数据同步工具**：包括 `LBEILC/StrongholdAssistant`（248★，旁路抓包 + OCR + 实机布阵模型）、`Moonfair/ASP_Assistant`（36★，Apache-2.0，MaaFramework 驱动 + 可选内存读取）、`GBDJXB/Stronghold-Protocol-Next`（WGC + MAA OCR + SQLite 知识库）等。

---

## 2. 全量对比总表（指定 8 仓库 + 补充发现关键仓库）

> 说明：下表主表列出任务指定核查的 8 个线索仓库；扩展表列出调研过程中检索到的关键遗漏仓库（高 Star / 高技术复用价值）。

### 2.1 任务指定核查的 8 个仓库

| # | 仓库 | 语言 | Star / Fork | 最近推送 (UTC) | 许可证 | 支持赛季 / 模式 | 核心能力与架构亮点 | 复用评级 |
|---|---|---|---|---|---|---|---|---|
| 1 | [`134820134820/Arknights-Stronghold-Rust`](https://github.com/134820134820/Arknights-Stronghold-Rust) | Rust | 6 / 2 | 2026-12-30 | `GPL-3.0` | **`act3autochess@V3_1_1`**；单人 `mode_single_1..20` + 联机 `mode_multi_*` 1–4 席；含隐秘核心 | 纯 Rust 全量战斗+整局状态机；**30fps/首领20fps 确定性推演**；比 JS 快 **13.3×/14.9×**；提供 `match` JSON-lines、`simcore-ffi` 动态库（ABI 6）、`Session::clone()` 内存分叉，以及面向实机对齐的 **`live_view`/`live_project`/`live_plan`/`live_battle` 外部对局接口** | **直接复用（首选引擎，条件：接受 GPL-3.0）** |
| 2 | [`ArkStrongholdRL/ArkGuardRL-Core`](https://github.com/ArkStrongholdRL/ArkGuardRL-Core) | Rust (PyO3) | 2 / 1 | 2026-12-31 | `GPL-3.0` | **`act3autochess@V3_1_2`**；`mode_single_20` + `mode_multi_abyss`；含隐秘核心（R15）与 `diy` 自选 | Rust 内核 + **PyO3 直接暴露 Python Gymnasium/Env 接口**（`Act3Env`）；支持 `save/load`、**中途接管 `mid=True`**、`placement="external"` 外部布阵；内置 **`LiveEngine`** 实机观测/候选动作/`preview`/`layout`/`evaluate`/`kill_chance`；附独立原生回放查看器 `ArkGuardRL-Viewer` | **直接复用（极佳 Python RL 环境候选）** |
| 3 | [`sganggs/Stronghold-Protocol`](https://github.com/sganggs/Stronghold-Protocol) | JavaScript (Node 22+) | 2032 / 437 | 2026-12-27 | `GPL-3.0` | 6 个官方版本，含 **`act3autochess@V3_1` / `V3_1_1`**（第三期下半/第三期上半/规程·序列Ⅰ）；单人 1–20 + 1–4 联机；含 R15 隐秘核心与 10 领袖 | 社区生态基座；确定性强同步浏览器战斗模拟 + Node 服务端状态机；40 策略、26 盟约、5 格装备、每局禁用抽选；完整插件系统、官方数据同步工具、规则文档 `docs/design/` 最全；作为规则真理源与浏览器复盘参考 | **直接复用 / 规则参考（若做离线高速 RL 建议搭配 Rust 版）** |
| 4 | [`CarlosDJY/garrison-rl`](https://github.com/CarlosDJY/garrison-rl) | Python (+Node) | 6 / 1 | 2026-11-22 | `GPL-3.0` | 单人规程 1–20（`act3autochess` 规程版，基于 `Stardust-minus/Stronghold-Protocol` 固定 commit） | Node 子进程 Gym 桥接 + BC + PPO；**发布 sp3.pt/sp_bc.pt 权重**（L20 胜率 ~44%）；包含 **`sp_fight.py` 神经战斗结果预测模型**（预测掉血、无漏怪、层数增益、领袖伤害占比）与 `sp_layout.py` 站位模型；附“首领×盟约”胜率表 | **参考借鉴（架构与神经战斗模型参考；无隐秘核心高阶覆盖且绑定旧 commit）** |
| 5 | [`UnknownGlyph/GarrisonFarm`](https://github.com/UnknownGlyph/GarrisonFarm) | Python (+Node) | 11 / 1 | 2026-11-17 | **无 LICENSE** | 极速模拟刷角标 + **规程 1–20**（单人，无联机/隐秘核心完整证明） | MAA 配置 + MaaFramework + PaddleOCR/RapidOCR 自动极速模拟刷角标；`garrison_sim/` 含 **31 维可解释计划层（GarrisonPlan）+ 固定规则执行层**、配对种子扫描、按领袖查表（L5 胜率 67.9%→75.4%）；`rl_live.py` 实机 PPO 接入（README 明确称训练未完成、真机 Boss 通过率低） | **参考借鉴（无 LICENSE，仅限思路参考，不可复制代码）** |
| 6 | [`LBEILC/StrongholdAssistant`](https://github.com/LBEILC/StrongholdAssistant) | C# (.NET 8 + Node + WPF) | 248 / 21 | 2026-12-30 | **`GPL-3.0-only`（2026-12-23 起；`LICENSE.upstream` 为历史 Apache-2.0）** | **`act3autochess` / `V3_1_1`（规程·序列Ⅰ）**；217 干员、70 装备、26 盟约、61 策略；单人与联机机变/陪跑追踪 | 默认**旁路监听**游戏连接（需管理员权限）读取开局禁用/策略/敌情/盟约/资金/档位；可切截图 OCR（MaaFramework OCR/模板）；**`data/fetch_spdatabase.py` 一键拉 PRTS/Kengxxiao 官方数据与皮肤头像**；内置 `garrison-sp3/sp3.onnx` 经济模型与 AlphaArk 原生站位推理（权重 CC BY-NC 4.0）；推荐站位/路线/算下回合经济 | **参考借鉴（数据同步脚本、ROI 思路与旁路/截图分层架构；注意 GPL-3.0-only 与 C#/Windows 技术栈）** |
| 7 | [`CuteFu/arknights-stronghold-protocol-toolkit`](https://github.com/CuteFu/arknights-stronghold-protocol-toolkit) | Python 3.11–3.13 | 1 / 2 | 2026-12-10 | **`MIT`** | **`act3autochess@V3_1_1`**；Windows PC 客户端；极速模拟 + 标准模拟规程 1–10（含第 15 回合隐秘检查） | **原生 MIT 许可**；MaaFramework 窗口截图 + RapidOCR + ONNX Runtime + Windows 输入代理；完整本地 **MCP stdio 服务** + Codex Skill + DeepSeek Flash 运行器；`anchors.npz` / `season-sprites.npz` / `assets/current.json` / `combat_analysis.py` / `dashboard.py`；14 局实测 158 回合 36.36s/回合 | **直接复用 / 参考借鉴（MIT 许可最宽松，适合直接借鉴感知、MCP 接口与战斗采样设计；需补 Redroid Linux/ADB 适配）** |
| 8 | [`Ancientea/MaaAutoReverse`](https://github.com/Ancientea/MaaAutoReverse) | Python | 25 / 4 | 2026-03-22 | **无 LICENSE** | **早期「卫戍协议：盟约」老赛季**（2026-03，非 `act3` 规程） | 基于 **MaaFramework**（`Context.run_recognition_direct` 内置 OCR，不再依赖 Python `rapidocr_onnxruntime`）的自动倒转、买保留干员/道具、手牌满判定、F8/F9 热键；支持 Win32 与 ADB 控制器；带一套经验性的画面变化/稳定阈值（`change_threshold`/`stable_threshold`）防连击/漏识别参数与 Maa 资源包示例 | **参考借鉴（画面稳定阈值、Maa 内置 OCR 调用与倒转状态机参考；老赛季且无 LICENSE）** |

### 2.2 调研补充发现的遗漏高价值仓库

| 仓库 | 语言 | Star | 最近推送 (UTC) | 许可证 | 支持赛季 / 模式 | 核心亮点与价值 |
|---|---|---|---|---|---|---|
| [`Archettto/alpha-ark`](https://github.com/Archettto/alpha-ark) | Rust + Python | **82** | 2026-12-30 | 代码 `GPL-3.0-or-later`；权重/报告 `CC BY-NC 4.0` | **`act3autochess@V3_1_1`**；单人规程 20 + 联机终极模拟；**6 个隐秘核心全测** | **当前最强开源 Rust 规则+RL 引擎**：修正上游 100+ bug，内置 **`SH_ENEMY_BUFFS` 实机规程 20 / 联机终极增益表**（修正 JS 第 13 回合血量仅实机 39% 的问题）；10 线程 1000 局含 5 分支 ~150s / 120 线程 ~25s；econ-v0.4.0 单人 6 核均胜率 98.0%（试打 98.8%），联机 3 规则队友下 71.4%→搜索 83.0%；提供 `prepfin` 前端接口。局限：技能/模组固定、自选仅 5 阶、经济模型仅训「复奏」 |
| [`ArkStrongholdRL/ArkHarness`](https://github.com/ArkStrongholdRL/ArkHarness) | Python (+C# Launcher) | **11** | 2026-12-31 | `GPL-3.0` | **`act3autochess@V3_1_2`**；单人与联合模拟 | **最成熟的 MaaFramework 实机流水线框架**：`assets/resource/pipeline/*.json` 覆盖 40+ 界面节点；支持 MuMu/ADB/ModAVD Extras/官方 AVD/Win32/macOS；**`shop_faces.onnx` 卡面分类（203 类）** + 自训数字 OCR v4 + PP-OCRv6；多模型适配器（AlphaArk/Siracusa V23/Solo20/MCP）；事件与插件系统；完整观测采集与故障包/视频回放 |
| [`Stardust-minus/Stronghold-RL`](https://github.com/Stardust-minus/Stronghold-RL) | JS + Python | **20** | 2026-11-28 | `GPL-3.0` | `act2autochess` / `act2@V2_1` / **`act3@V3_1`**；单人 ABYSS + 4 人联机 ABYSS | **最完整的 RL 方法论与实验档案**：MLP(1.55M) / EntityTransformer v5(2.72M) + 常规摆位 picker c9 + 首领摆位 xboss-v3；完整 60M–90M 步 BC→PPO→ABYSS 课程→KL 锚定联机训练配方；纯 JS CPU 推理 2ms/24ms；记录体系与失败分析极详尽 |
| [`JayziLi/siracusa-ai`](https://github.com/JayziLi/siracusa-ai) | Rust + Python | 4 | 2026-12-27 | 代码 `GPL-3.0-or-later`；权重 `CC BY-NC 4.0` | **`act3autochess`** 规程 20 隐秘核心（叙拉古/维多利亚） | 模拟引擎 24k 局胜率 94.2%（叙拉古）/ 96.1%（维多利亚），模拟 6 隐秘核心（约 40s 击破）；实机接入通过读取 **MuMu 内存** + 触控点击（无 OCR），V23 实机 5/5 通关但依赖特定账号练度，且 README 明确警示封号风险 |
| [`Moonfair/ASP_Assistant`](https://github.com/Moonfair/ASP_Assistant) | C# (.NET 8) | 36 | 2026-12-04 | **`Apache-2.0`** | `act3autochess@V3_1_1` 规程；含隐秘核心路线图 | MaaFramework 驱动实时悬浮侧栏；OCR 商店/场上/备战区与核心/附加盟约 Ban 识别；可选读取游戏内存数据页；**内置 10 位首领巡逻点/寻路图与 `battle_operator_names.json`**；Apache-2.0 |
| [`GBDJXB/Stronghold-Protocol-Next`](https://github.com/GBDJXB/Stronghold-Protocol-Next) | C++ | 0 | 2026-12-29 | **无 LICENSE** | `act3autochess` 规程（PC 端，仅观测） | WGC 截图 + 可重放存档（QPC 100ns 时间戳）+ 本地 MAA PaddleOCR ONNX Runtime 识别 + SQLite 静态知识库与来源版本追踪；识别器 v10 在录屏包上回合/资金无误读 |
| [`Mathchen666/stronghold-protocol-tactical-console`](https://github.com/Mathchen666/stronghold-protocol-tactical-console) | JS / Python / PS | 0 | 2026-12-10 | 代码 `MIT`；数据 `CC BY-NC-SA 4.0` | `act3autochess` 规程 | 纯本地不读内存；Windows.Media.Ocr 只裁切底部商店名称栏；实时经济规划、购买顺序、三连提示与 Ban 推导 |
| [`HankDUMPLINGZhong/Stronghold-Protocol-AI`](https://github.com/HankDUMPLINGZhong/Stronghold-Protocol-AI) | JS | 14 | 2026-11-02 | `GPL-3.0` | `sganggs` 网页复刻版（第二期下半等老纲） | 网页版精干 AI 插件（图图/祖玛玛/拉维妮娅），纯规则本地决策；提供了网页复刻版 AI 插件与联机协同逻辑参考 |
| [`ModAVD/ModAVD`](https://github.com/ModAVD/ModAVD) | Python (+QEMU/C++) | **226** | 2026-12-31 | `Apache-2.0` | 通用 Android 17 模拟器（运行明日方舟） | 开源安卓模拟器，支持无头后台多开、**`ModAVDExtras` 共享内存高速截图 + MaaTouch**、兼容 MAA/ArkHarness/MCP；注意当前 macOS/Linux 仍在支持中（Windows 优先） |
| [`ArkStrongholdRL/ArkHarness-ShopRecognition`](https://github.com/ArkStrongholdRL/ArkHarness-ShopRecognition) | 权重说明 | 0 | 2026-12-15 | `Apache-2.0` | V3_1_2 商店卡面分类 | `shop_faces.onnx` 输入 `[1,3,104,108]` RGB float32，输出 203 类（0=弃权/背景 + 144 干员 + 58 物品），直接接入 MaaFramework `NeuralNetworkClassify` |
| [`ArkStrongholdRL/ArkGuardRL-Viewer`](https://github.com/ArkStrongholdRL/ArkGuardRL-Viewer) | Python | 0 | 2026-11-12 | `GPL-3.0` | V3_1_2 轨迹与战斗帧回放 | 独立轨迹仪表盘 + `arkguardrl/native-battle-replay-v1` 30Hz 原生战斗帧回放 |
| [`jiyideshenke/alpha-ark-cond`](https://github.com/jiyideshenke/alpha-ark-cond) | Rust | 2 | 2026-12-23 | `GPL-3.0` / 权重 `CC BY-NC 4.0` | 盟约（V3_1）条件模型 | 单网络适配 60 策略 × 5 技能 loadout × 10 核心盟约组 |
| [`dazauzai/ak-sweep`](https://github.com/dazauzai/ak-sweep) | HTML | 3 | 2026-11-16 | `MIT` | 规程 | 阵容配装器、技能对照与出怪规律整理 |

> 另核查了 `MaaAssistantArknights/MaaAssistantArknights`（25345★，AGPL-3.0）与 `MaaXYZ/MaaFramework`（5466★，LGPL-3.0）：MAA 主干仓库的 `resource/Arknights-Tile-Pos` 中仅有至 `act2autochess` / `act3d0` 的瓦片坐标，**主仓库未见 `act3autochess` 完整流水线**；社区实际广泛直接基于 MaaFramework Python/C# SDK 自建卫戍协议流水线（ArkHarness、MaaAutoReverse、ASP_Assistant、CuteFu Toolkit 均如此）。

---

## 3. 核心项目深度核实

### 3.1 模拟器与规则引擎对比

| 维度 | `sganggs/Stronghold-Protocol` | `134820134820/Arknights-Stronghold-Rust` | `Archettto/alpha-ark` | `ArkStrongholdRL/ArkGuardRL-Core` |
|---|---|---|---|---|
| 语言 / 接口 | Node.js/浏览器 JS；函数调用 / HTTP+WS | Rust；`simcore` JSON-lines + `simcore-ffi` + Rust 库 | Rust `sh_env` + 环境变量开关 + `prepfin` JSON | Rust + **PyO3 Python Gymnasium (`Act3Env`)** + `LiveEngine` |
| 赛季版本 | `act1`/`act2`/`act3@V3_1`/`V3_1_1`（6 版本并存） | **`act3autochess@V3_1_1`** | **`act3autochess@V3_1_1`**（带 12-02 补丁） | **`act3autochess@V3_1_2`** |
| 帧率与时序 | 确定性逐帧（约 15–30 tick/s，具体见 `engine.md`） | **30fps 普通 / 20fps 首领**；`clock="device"` | 真实战斗 + 实机时序修正开关 `SH_REAL_FIXES` | 30Hz（Viewer 默认每 100ms 采样 3 tick） |
| 速度 | 单线程约 67.4 ms/场（基准 1×） | **13.3× 单线程 / 14.9× 12 线程** | 10 线程 1000 局(含隐秘5分支)~150s；120 线程 ~25s | Rust 原生内核（无公开同口径毫秒表） |
| 实机对齐程度 | 原版 JS 复刻，部分高难数值/时序偏易（如规程 20 R13 血量仅实机约 39% 等旧差异；0.4.2 持续跟进） | 自称结合实机修正 900+ 细节；但 README 承认：**单人 9–14 级敌人强度为估计值、联机 R11–15 未跟 12-23、装备出货概率为样本估计** | **实机对齐最严**：内置 `enemy_buffs_single20.json` / `enemy_buffs_multi_abyss.json`；修正 100+ 复刻 bug、移速、联防/首领超时、召唤物禁上射击台等 | 移植 AlphaArk v0.3.2 + `alpha-ark-cond` 60 策略条件输入；支持 `mid=True` 与真实实机数据回灌对拍 |
| 联机 / 隐秘核心 | 完整 1–4 联机 + R15 隐秘核心 | 完整 1–4 联机（含 `teamShare` 单人折算团队）+ 隐秘核心 | 4 席终极模拟 + **每局 6 个隐秘核心全部打一遍** | `mode_single_20` 为主，`LiveEngine` 支持 `mode_multi_abyss` |
| 数据版权 / 许可 | `GPL-3.0-or-later`；官方数据不含在代码许可内 | `GPL-3.0-or-later`；数据包 `act3autochess-v3_1_1-data-r8.tar.gz` 在 Release | `GPL-3.0-or-later` 代码；权重/报告 `CC BY-NC 4.0`；游戏数据归原权利人 | `GPL-3.0-or-later` 代码；布阵权重 `CC BY-NC 4.0` 托管于 ModelScope |

**关键洞察**：
- `sganggs/Stronghold-Protocol` 是**最全的规则/机制宝库**（尤其是 40+ 策略、全干员/模组、联机协议、浏览器原生回放、插件与反作弊/对拍体系），但纯 JS 速度不适合在 RTX PRO 6000 上跑数亿步 RL。
- `Arknights-Stronghold-Rust`（v0.3.4）在**接口完整性、FFI 稳定性（ABI 6）与 1–4 席通用状态机**上最独立通用，且提供极罕见的 **`live_view` / `live_project` / `live_plan` / `live_battle`** 外部对局投影协议——这正是 AutoStronghold 做「真机 OCR 读数 → 规则引擎校验/补全 → 合法动作生成/逐步拆解拖拽」的直接蓝本。
- `Archettto/alpha-ark`（82★）在**实机敌人强度对齐与高难 RL 实证**上最强（单人规程 20 隐秘核心全清 95.5%–96.4%，联机带搜索 83.0%），且已经解决“经复刻版训出高分、上真机却打不过”的致命坑（明确把 R1–R15 实机增益、超时、移速做成开关）。
- `ArkGuardRL-Core` 是唯一提供**干净 Python/PyO3 Gymnasium 接口 + Save/Load + `mid=True` 中途恢复 + `LiveEngine`** 的项目，但仅默认单人规程 20 较成熟、且规则移植自 AlphaArk v0.3.2。

### 3.2 RL 实验与神经预测模型对比

1. **`Stardust-minus/Stronghold-RL`（20★）**：最诚实的“避坑宝典”。
   - 明确发现：全部决策交给单个网络学不动；把策略分工为 **经济策略网络（MLP 1.55M 或 EntityTransformer v5 2.72M，部署仅 1.18M）+ 常规摆位 picker c9 + 首领摆位 xboss-v3**，两者合计贡献 `+0.13 ~ +0.20` 胜率。
   - 纯 JS CPU 推理耗时：MLP ~2ms/步，Transformer v5 ~24ms/步，无需 GPU。
   - 支持 ABYSS 课程学习（5M → 60M → 90M）及 KL 锚定的 4 人联机阶段（`coop4h1:ABYSS`）；明确指出 v5 Transformer 在联机阶段缩减失败，而 MLP 联机成功。
2. **`CarlosDJY/garrison-rl`（6★）**：
   - 训练了规程 1–20 经济策略 `sp3.pt`（L20 胜率 41%–44%），但发现模型“叠层不够（190/80/35 vs 模拟 450–550）”，且“矩兽（~3–10%）、茧（~5–22%）是调度中心决策解决不了的弱首领，核心瓶颈在站位/特殊打法”。
   - 极大参考价值的是 **`sp_fight.py`**：从战场干员/精锐/瓦片/装备、盟约人数层数、敌群、规程等级与回合出发，预测 **掉血、是否无漏怪、各盟约层数增益、领袖伤害占比/是否击破、下回合资金变化**——这正是 AutoStronghold `architecture.md` 中 `Neural Combat Ensemble` 的现成参考实现！
3. **`UnknownGlyph/GarrisonFarm`（11★）**：
   - 实证了重要结论：复刻版自带规则 AI 在规程 5 上“带排练（预演真实战斗种子）”98% vs“不排练”70%，差 **28 个百分点**，证明**站位与地图理解是最大杠杆**；且按“最终领袖”查表选主盟约使规程 5 胜率从 67.9% 提至 75.4%（+7.5pp）。
   - 作者明确承认：其纯规则固定策略能“人和脚本都照做”，但若无模拟器/战斗推演，单靠 31 维计划层无法打赢高难首领；其 `rl_live.py` 实机训练尚未完成，Boss 通过率低。

### 3.3 实机自动化、感知与侧栏工具对比

| 项目 | 自动化框架 / 控制器 | 屏幕感知方式 | 是否读游戏内存/抓包 | 可直接拿的资产 | 许可与限制 |
|---|---|---|---|---|---|
| `ArkStrongholdRL/ArkHarness` | MaaFramework 6.1+；MuMu/ADB/AVD/ModAVD Extras/Win32/macOS | Maa pipeline 40+ 节点 + **PP-OCRv6** + 自训数字 OCR v4 + **`shop_faces.onnx` 203 类卡面分类** + 棋盘/手牌/装备模型 | 否（纯画面） | 全套 1280×720 标定坐标 `assets/calib/board.*.json`、`hand.json`、`slots.json`；`tools/calibrate_board.py`；单帧回放 `tools/replay_vision.py`；多模型适配器协议与插件系统 | GPL-3.0；含非商业模型与静态子模块 |
| `CuteFu/arknights-stronghold-protocol-toolkit` | MaaFramework 窗口截图 + 自建 Win32 输入代理 | RapidOCR + ONNX Runtime + `anchors.npz` / `season-sprites.npz` 模板锚点 | 否（Windows PC 窗口） | **MIT 许可**；`assets/current.json` + `assets/shop.json`（V3_1_1 商店概率与收入表）；MCP stdio 工具集（`observe`/`compare_economy`/`prepare_round`/`apply` 等）；战斗采样 `combat_analysis.py`；本地看板 | 仅 Windows PC，规程 1–10 已实测；Linux/ADB 未适配 |
| `LBEILC/StrongholdAssistant` | C# WPF + WebView2 + MaaFramework/ADB 截图 | OCR 商店名称/场上/备战干员 + 旁路抓包 | **默认旁路监听游戏连接**（非内存，需管理员权限）；也可切回截图 | `data/fetch_spdatabase.py`（按赛季拉 PRTS/Kengxxiao 表、皮肤映射、头像图标）；`data/garrison_board_refs.json` / `garrison_routes.json` / `garrison_spawns.json`；`sp3.onnx` 模型加载示例 | GPL-3.0-only；Windows x64 |
| `Moonfair/ASP_Assistant` | MaaFramework + .NET 8 悬浮窗 | OCR 商店/场上/备战区 + 核心/附加盟约 Ban 识别 | 可选读取游戏内存（数据页） | **Apache-2.0**；`data/battle_operator_names.json`、`data/boss-routes/*` 首领巡逻/寻路图与坐标 | Windows |
| `Ancientea/MaaAutoReverse` | MaaFramework（Win32 / ADB） | Maa 内置 OCR（`run_recognition_direct`） | 否 | 画面变化与静止稳定阈值（`change_threshold`/`stable_threshold`/`stable_timeout`）与防连击间隔思路 | **无 LICENSE**；老赛季 |
| `GBDJXB/Stronghold-Protocol-Next` | 仅观测（不发输入） | WGC 捕获 + 可重放存档 + MAA OCR ONNX Runtime | 否 | WGC QPC 时间戳存档格式、SQLite 静态知识库设计参考 | **无 LICENSE** |
| `UnknownGlyph/GarrisonFarm` | MAA 设备配置 + MaaFramework + PaddleOCR/RapidOCR | OCR 识别 1920×1080 | 否 | 极速模拟自动重开与刷角标状态机、Leader×MainBond 查表方法 | **无 LICENSE** |
| `JayziLi/siracusa-ai` | MuMu 1920×1080 触控模拟 | **无 OCR**，直接读取 MuMu 内存 | **是（读进程内存）** | 模型推理速度与警戒（封号风险、账号练度强绑定） | 代码 GPL-3.0 / 权重 CC BY-NC 4.0；合规风险高，**不推荐仿效读内存** |

---

## 4. 许可证与合规风险核对

调研中确认了极易踩坑的许可证事实：

1. **高度集中在 GPL-3.0（或 GPL-3.0-or-later / GPL-3.0-only）**：
   - `sganggs/Stronghold-Protocol`：`GPL-3.0-or-later`
   - `134820134820/Arknights-Stronghold-Rust`：`GPL-3.0-or-later`
   - `ArkStrongholdRL/ArkGuardRL-Core`：`GPL-3.0-or-later`
   - `Archettto/alpha-ark`：`GPL-3.0-or-later`（代码）；权重/报告 `CC BY-NC 4.0`
   - `ArkStrongholdRL/ArkHarness` / `ArkGuardRL-Viewer` / `ark-play-core`：`GPL-3.0-or-later`
   - `Stardust-minus/Stronghold-RL`：`GPL-3.0-or-later`
   - `CarlosDJY/garrison-rl`：`GPL-3.0`
   - `LBEILC/StrongholdAssistant`：`GPL-3.0-only`（2026-12-23 起；`LICENSE.upstream` 仅代表早期 Apache-2.0 贡献/上游，**不可误判当前主仓是 Apache-2.0**）
   - `JayziLi/siracusa-ai`：代码 `GPL-3.0-or-later`；权重 `CC BY-NC 4.0`
2. **宽松许可证项目（可用于直接参考/复用代码片段）**：
   - `CuteFu/arknights-stronghold-protocol-toolkit`：**MIT**（注意其引用的 StrongholdAssistant 历史代码按 Apache-2.0 署名，但其自身原创代码与文档为 MIT）
   - `Moonfair/ASP_Assistant`：**Apache-2.0**
   - `ArkStrongholdRL/ArkHarness-ShopRecognition`：**Apache-2.0**
   - `Mathchen666/stronghold-protocol-tactical-console`：代码 **MIT** / 数据文档 `CC BY-NC-SA 4.0`
   - `ModAVD/ModAVD`：**Apache-2.0**
   - `MaaXYZ/MaaFramework`：**LGPL-3.0**（官方 Python/C# 绑定建议动态链接/独立进程调用，符合项目 `architecture.md` 复用路线）
   - `dazauzai/ak-sweep`：**MIT**
3. **无 LICENSE 项目（法律上默认保留所有权利，严禁复制其代码）**：
   - `UnknownGlyph/GarrisonFarm`（无 LICENSE）
   - `Ancientea/MaaAutoReverse`（无 LICENSE）
   - `GBDJXB/Stronghold-Protocol-Next`（无 LICENSE）
   - 仅可阅读其公开文档中的**方法论/参数思路**，不要 copy 源码文件。
4. **AI 模型权重与游戏数据的独立条款**：
   - 几乎所有项目的《明日方舟》名称、美术、文本、官方解包数据均归鹰角网络所有，**不适用 GPL**，且多个项目明确标注“严禁商业/盈利”。
   - AlphaArk / ArkGuardRL-Core / Siracusa 的模型权重采用 **`CC BY-NC 4.0`（非商业）**，即便代码是 GPL 也不能商业再分发权重。
   - 注意：官方解包数据在 `architecture.md` 中已规划直接从 PRTS 托管的 `torappu.prts.wiki/gamedata/latest/excel/` 同步，规避社区仓库二次打包数据版权与版本漂移问题。
5. **游戏客户端安全/合规风险**：
   - `StrongholdAssistant` 的旁路抓包与 `ASP_Assistant`/`JayziLi/siracusa-ai` 的读游戏内存，README 明确列出“账号风险 / 可能违反用户协议”。AutoStronghold 应坚持 **Redroid/Waydroid/模拟器标准 ADB/MaaFramework 截图 + 触控**，不读取内存、不抓包、不注入。

**GPL 传染性对 AutoStronghold 的影响结论**：
- 若 AutoStronghold 仅个人研究/学习使用且不对外分发衍生二进制，使用本地工具无现实分发风险；
- 若未来对外开源或分发：**一旦直接链接/复制 `Arknights-Stronghold-Rust` / `alpha-ark` / `ArkGuardRL-Core` / `ArkHarness` 的 GPL 代码进 AutoStronghold 代码库，AutoStronghold 整体需以兼容 GPL-3.0 方式发布**。
- 若希望 AutoStronghold 保持 MIT/Apache 等宽松许可，则**不能拷贝 GPL 代码**；应通过**独立子进程 + stdin/stdout JSON-lines 协议调用**（个人本地自用无碍），或基于 PRTS 数据与公开规则平衡独立实现、只消费公开非受限的数据模式/数值校准表。

---

## 5. 最终推荐复用策略

### 5.1 分模块直接复用 vs 借鉴决策

| 模块 | 推荐策略 | 首选参考/复用目标 | 具体集成建议 |
|---|---|---|---|
| **1. ADB 抓屏 / 触控 / 基础图识别** | **直接复用** | `MaaXYZ/MaaFramework`（LGPL-3.0） | 保持 `architecture.md` 的 Python `maafw` SDK + MaaTouch 路线；参考 `ArkHarness` 的 1280×720 标定与多控制器（ADB/ModAVD Extras/AVD）封装；参考 `MaaAutoReverse` 的画面变化/稳定阈值（`stable_threshold`、`stable_timeout`、`action_interval`）做动画等待 |
| **2. OCR 与卡面/实体感知** | **直接复用 / 高度借鉴** | MaaFramework 内置 OCR + RapidOCR；参考 `ArkHarness` / `ArkHarness-ShopRecognition` / `CuteFu` | 1) 商店卡面固定 ROI 可用 **203 类轻量 ONNX 分类器**（`shop_faces.onnx` Apache-2.0，`[1,3,104,108]`）或 RapidOCR 名称栏裁剪+词典校验（防皮肤/图标干扰，参考 StrongholdAssistant & CuteFu）；2) 数字识别用专用数字 OCR v4 / RapidOCR；3) 棋盘/整备/装备标定坐标直接参考 `ArkHarness` `assets/calib/board.*.json`（从 PRTS 地形数据自动校准 `tools/calibrate_board.py`，而非硬编码） |
| **3. 静态游戏数据同步** | **直接复用思路** | PRTS 官方托管表（`architecture.md` 已定）+ 参考 `LBEILC/StrongholdAssistant/data/fetch_spdatabase.py`、`CuteFu/sync_season.py` | 以 `act3autochess` `V3_1_1` 为唯一数据源版本表，建立本地 `KnowledgeBase` 缓存 + SHA-256 版本元数据；禁止引用旧 `act2` 表；同步维护 `source_metadata.json`（赛季、上游修改时间、版本号） |
| **4. 实机状态校验 / 动作投影** | **高度借鉴（接口范式）** | `134820134820/Arknights-Stronghold-Rust` 的 `crates/live`（`live_view`/`live_project`/`live_plan`/`live_battle`）；`ArkGuardRL-Core` 的 `LiveEngine` | 即使不直接链接 GPL 代码，也应**照搬其契约设计**：真机感知只上报“本席当前可见字段”（不可见字段为 `null` 并列入 `unknown`，绝不用 0 猜填）；用确定性规则引擎校验视觉读数冲突（`conflict`）并输出 `live_project` 预期反馈（`checks` 路径 + 读回验证）+ `live_plan` 把整盘阵型拆解为逐次拖拽/转向步骤 |
| **5. 离线模拟器与 RL 环境** | **见 5.2 专项决策** | 优先组合：**物理 Rust 模拟器 + 神经战斗模型残差/兜底** | 详见 5.2 |
| **6. 神经战斗评估器（Neural Combat Ensemble）** | **借鉴 `garrison-rl/sp_fight.py` 思路** | `CarlosDJY/garrison-rl` `sp_fight.py`（GPL 仅参考思路） | 预测输出对齐 `architecture.md`：无漏怪概率 `p_perfect`、离散掉血分布 `P(ΔLP)`、各盟约层数增量、领袖伤害占比/击破概率、下回合经济变化；用 3–5 模型集成方差 `σ²` 做保守 Dyna 惩罚 |
| **7. 策略网络架构与推理优化** | **高度借鉴 `Stronghold-RL` / `alpha-ark`** | `Stardust-minus/Stronghold-RL`（层次化 RL 分工）、`Archettto/alpha-ark`（经济注意力网络 + `prepfin` 收尾换人/选叠层方案） | 实验证实“单一网络学不动 → 经济决策网络 + 站位生成/打分模型 + 联机队友 Token”最有效；遵循 `architecture.md` 形态 A 小型化策略（15M–30M，部署可导出纯 CPU/ONNX 2–10ms）；`GameState` 保留 `allies`（参考 `alpha-ark` `tmu`/`tmf` 与 `Stronghold-RL` 队友快照 3 时点：开局/回合初/回合末） |
| **8. 联机扩展（Phase 2）** | **直接借鉴协议与课程** | `Stardust-minus/Stronghold-RL` 联机阶段；`134820134820` `teamShare`/`teamLp`；`alpha-ark` 联机规则 | 单人带 `teamShare` 字段即可无缝模拟联机单席（隐藏关层数门槛/首领超时按比例折算）；联机采用多席位交替决策 + 队友快照 token + KL 锚定防单人退化 |

### 5.2 核心问题专项回答：第 3 项——离线模拟器路线选型

**问题**：离线休整期/战斗模拟器到底该直接复用现成 Rust/JS 模拟器，还是坚持“精确休整期规则 + 神经战斗模型”的混合方案？

**明确结论**：
> **不应放弃现成 Rust 确定性物理战斗模拟器；但也不应只靠单一物理模拟器盲信其数值。最优工程路线是“主物理模拟器（Rust）+ 神经战斗集成模型（校准/兜底/快速前瞻）”的复合环境，而非纯神经模型替代物理模拟。**

**理由（基于上述全部开源项目的实证数据）**：
1. **纯神经战斗模型无法胜任主训练环境（OOD 与 Sim2Real 崩溃风险极高）**：
   - 《卫戍协议·规程》单场战斗包含上千个干员/技能/模组/装备/召唤物/盟约层数/地形阻挡/朝向/高难隐秘核心（6 种核心 + 10 领袖）的逐帧交互，且真实战报样本量在 Phase 1 仅 500–1,000 局（5,000–10,000 波次）。
   - 用这么小的真实战报训一个 3–5 模型神经集成去指导 PPO/MCTS 探索百万量级的合法棋盘/站位组合，必然被小样本方差主导；策略网络会迅速“钻空子”（exploit 神经模型预测误差）。连 `garrison-rl`（虽仍基于物理模拟器）在 L20 也只有 41–44% 胜率，而 `alpha-ark` 与 `Stronghold-RL` 之所以在规程 20 / 终极联机突破 90%–98% 模拟胜率，全部依赖的是**真实逐帧物理战斗模拟器**跑上万局/轮的 PPO。
2. **现成 Rust 模拟器已经成熟到“无必要重复造轮子”**：
   - `Arknights-Stronghold-Rust`（v0.3.4）、`alpha-ark`（v0.4.0）、`ArkGuardRL-Core`（V3_1_2）均已复刻 30fps/20fps 逐帧物理战斗 + 1–4 席完整状态机 + 隐秘核心；CPU 多线程吞吐可达每秒数十至数百场完整 15 回合对局，在 RTX PRO 6000 机器数十/上百 CPU 核上可把 RL 训练提速到 JS 版 13× 以上。
   - 自己从零手写第二套全干员/全机制物理战斗引擎，工程成本极高（`sganggs` 累计近 3000 文件、Rust 版经历 900+ 细节修正、AlphaArk 修正 100+ bug 才对齐实机）。
3. **为什么仍需保留“精确休整期规则 + 神经战斗模型”混合组件**：
   - 物理模拟器并非 100% 等于实时国服官服客户端：例如 `Arknights-Stronghold-Rust` 明确承认单人 9–14 级敌人强度为估计值、联机 11–15 回合尚未跟进 12-23 更新、装备出货概率为样本估计；`alpha-ark` 的实机敌人增益表也是按实机测量整理的近似；联机队友行为在模拟器中由规则/代理模型代替。
   - **神经战斗集成模型（Neural Combat Ensemble）的最佳定位不是取代物理模拟器，而是承担三项关键职责**：
     - **(A) Sim2Real 残差校准器（Residual Calibrator）**：对比“物理模拟器预测 vs 6750 GRE 真机实测”，学习 `ΔLP` 残差与异常修正；在离线 RL 奖励中注入基于真机残差分布的置信惩罚。
     - **(B) 未知/低置信阵容安全哨兵与保守探索惩罚（Conservative Dyna）**：当策略探索出极高方差/模拟器未校准的新阵容（如 12-23 新平衡或跨档 DisabledBond），由神经集成方差 `σ²` 识别并赋予保守惩罚，同时标记该局面送回真机 6750 GRE 实测，闭环校准。
     - **(C) 轻量运行时快速评估代理（Runtime Surrogate）**：在 RX 6750 GRE 12GB 上做休整期摆阵快速取舍/MCTS 轻量前瞻时，神经网络可在 10ms 内给出多方案胜率粗排，避免在运行端反复调用重计算。
4. **具体落地方案（按许可证偏好二选一）**：
   - **方案 A（可接受项目 GPL-3.0 或仅个人研究）**：
     - 直接集成 **`Arknights-Stronghold-Rust` v0.3.4**（独立通用、支持 V3_1_1、1–4 席、JSON-lines/FFI 极其规范）或 **`Archettto/alpha-ark`**（实机增益对齐最细、6 核心全测，可通过其 `SH_ENEMY_BUFFS` 开关调实机难度）作为主离线物理环境；若需纯 Python Gymnasium 体验，也可适配 `ArkGuardRL-Core`（V3_1_2）。
     - 以 `sganggs/Stronghold-Protocol` 更新后的 `docs/design/` 与数据表做规则交叉对拍（决定性校验）。
     - 在其中保留 `Neural Combat Ensemble` 模块做真机残差校准与高方差保守惩罚。
   - **方案 B（要求 AutoStronghold 保持 MIT/Apache 宽松许可，不引入 GPL 代码）**：
     - 基于 PRTS 官方表独立实现休整期与规则校验层（可参考 `Arknights-Stronghold-Rust` 公开协议规范，但**不拷贝其源码**）；
     - 离线高速物理模拟器以**独立外部进程通过 JSON-lines/IPC 协议**对接（保持源码隔离），同时保留 `Neural Combat Ensemble` + 真机实测微调的健康混合方案；若完全不想接触任何 GPL 引擎，则“精确休整期规则 + 神经战斗集成模型”仍可作为无 GPL 备选，但需要 Phase 1 采集更大规模真机战报（建议扩至 >2,000 局）并利用 `alpha-ark` 公开的 `enemy_buffs_*.json` 数值特征做特征对齐以压制 Sim2Real 偏差。

---

## 6. 下一步行动建议

1. **Phase 0 立刻可做**：
   - 拉取/审阅 `MaaXYZ/MaaFramework` Python SDK 资源包规范，对照 `ArkHarness` 的 `assets/calib/*.json` 与 `CuteFu` 的 `recognition.py` / `assets/anchors.npz` 设计 1280×720 固定 ROI 标定表。
   - 同步 PRTS 官方 `act3autochess@V3_1_1` 数据表，并与 `CuteFu/assets/shop.json`、`StrongholdAssistant/data/fetch_spdatabase.py` 输出字段结构对齐，验证段位/商店等级/收入/概率表完整性。
2. **Phase 1 采样阶段**：
   - 借鉴 `CuteFu`（MIT）与 `ArkHarness` 的 `vision-replay` 离线回放机制，建立“录制截图 + `GameState` JSONL 对拍”单测，确保感知准确率 >99%。
3. **Phase 2 训练阶段**：
   - 尽快完成许可证策略拍板（是否接受 GPL-3.0）；如决定引入 Rust 模拟器，优先用 `Arknights-Stronghold-Rust` v0.3.4 或 `alpha-ark` 做离线基准对比测试（跑配对的单场 & 整局基准，核对与本相数据/实机战报的差异）。
   - 将 `garrison-rl/sp_fight.py` 的输入输出字段作为 `Neural Combat Ensemble` 起点定义。
4. **持续监测**：
   - 关注 `Archettto/alpha-ark`（82★，更新最快）、`134820134820/Arknights-Stronghold-Rust`（v0.3.4→战斗内核重构）、`ArkStrongholdRL/ArkGuardRL-Core`（V3_1_2 活跃更新）、`sganggs/Stronghold-Protocol`（官方赛季更新与规则修订）以及 `Arknights-Stronghold-Rust` 的 `live_view`/`live_project` 接口契约演进。
