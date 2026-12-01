# PyScene Agent Engine — 产品需求文档 PRD

> 文档状态：规划草案（可评审）｜版本：1.0.0｜更新日期：2026-12-01｜项目基础：PyScene Engine v0.1｜产品类型：开源优先、Python 优先、2D Agent-native 游戏开发工具
>
> **声明**：本文所列时间、成本、成功指标属于项目规划目标，不代表已经实现。现有 v0.1 实现和缺口记录见 [当前基线](#4-已知实现基线及缺口)。实施顺序及验收见 [ROADMAP.md](ROADMAP.md)。

## 0. 执行摘要

**一句话定位**：让人类与 AI Agent 使用相同、可验证的工程操作模型来创建、修改、运行和测试 2D 游戏。

**不是**：给 Pygame 添加一个聊天框；也不是重写 Godot 的渲染、物理、动画系统。

**是**：在轻量级 2D 引擎之上增加稳定的场景/资源 ID、类型化命令、原子或可恢复的变更、上下文查询、自动验证、审计与权限；后续用适配器复用 Godot 原生能力。

```
用户 / AI Agent
   ↓ 自然语言需求 + 显式约束
Agent Client（外部 Claude/Codex/自建 Agent，非引擎内必需品）
   ↓ CLI / MCP
PyScene Agent Gateway（权限、能力发现、参数校验）
   ↓
Project Index → Plan / Typed Commands → Staged ChangeSet
                                        ↓
                            Validate → Preview → Approval → Commit
                                        ↓
                       Pygame Runtime / Godot Adapter
                                        ↓
                            Tests / Trace / Artifacts
```

**北极星指标**：在定义清楚的 2D 游戏工程任务集上，Agent 生成的变更通过**机器校验与独立可重复的游戏测试**的比例，而不是“生成了多少代码”或“调用了多少工具”。

---

## 1. 问题、时机和差异化

### 1.1 现有游戏工作流的断点

| 断点 | 传统编辑器 | 仅接入普通 MCP | PyScene Agent-native 目标 |
|---|---|---|---|
| 工程语义 | 人类阅读节点/资产面板 | 工具返回大段文本 | 稳定 ID + Schema + 按需索引 |
| 修改 | 人类点击并保存 | Agent 单次工具操作 | 类型化命令 + ChangeSet + 前置条件 |
| 错误检测 | 运行游戏、人工目测 | 读取工具返回状态 | 静态/场景/行为/视觉四层验证 |
| 回滚 | 手工撤销或 Git | 工具逐步反向操作 | 整批变更可回放/恢复/回滚 |
| 多 Agent 协作 | Git 文件级冲突 | 同时操作互相覆盖 | 乐观锁、对象级冲突检测、审阅门禁 |
| 可审计 | 提交记录 | 分散调用日志 | 意图→命令→工件→验证→审批的证据链 |

### 1.2 产品差异化

已有 Godot MCP 社区工具可操作编辑器和游戏。PyScene **不以工具数量为壁垒**，以「可靠的工程变更协议」为主要创新对象。

差异化原则：
1. **Model-agnostic**：内核不内置、绑定任何大模型；任意 Agent 可通过受控 CLI/MCP 接入。
2. **Action-first, not chat-first**：文本是输入形式，结构化操作和可验证产物才是系统边界。
3. **Verifiable by default**：验证先于提交；无法测试的要求需显式标记人工验收项。
4. **Safe-by-construction**：默认只读、最小授权、可恢复；不把代码执行权限等同于修改节点权限。
5. **Backend-aware**：共享的是语义合同，不强制 Pygame 与 Godot 具备同构节点实现。

### 1.3 Why now（研发假设）

- Python 工具链适合快速定义 Agent 协议、单元测试与任务编排。
- Godot EditorPlugin、headless CLI 和资源系统让后续使用成熟引擎后端成为现实。
- MCP 已具备跨 Agent Host 的工具/资源等互操作基础，但它**不替代**交易、业务授权、项目版本控制与行为校验。
- **假设待验证**：结构化工作流能比“Agent 直接编辑源码和 JSON”显著降低项目损坏率与人工修复成本。P4/P7 必须以对照实验验证。

## 2. 产品愿景与目标

### 2.1 12 个月愿景

用户可以提交：

> 在当前 2D 项目新增一名沿路径巡逻的敌人；与玩家接触扣 10 点生命；必须保留现有角色控制；运行 30 秒模拟并截图，提交差异和测试结果。

引擎返回：

- 本次意图、涉及节点/脚本/资产、风险级别和计划；
- 带稳定引用的变更清单（新增/修改/删除及理由）；
- 自动验证证据（Schema、行为测试、运行 Trace、截图、性能信息）；
- 可接受、拒绝或撤销的 ChangeSet；
- 无法自动验证的美术或体验要求，明确标记待人工评审。

### 2.2 成功标准（均为目标值，非现状）

| 指标 ID | 指标 | v0.5 Alpha | v0.8 Beta |
|---|---|---|---|
| M01 | 黄金任务集完整通过率（固定预算内自动修复） | ≥70%，30 项 | ≥85%，60 项 |
| M02 | 已提交变更可回放、审计或回滚覆盖率 | 100% | 100% |
| M03 | 非法结构/未授权修改在提交前阻断率 | 100%（预设恶意样本） | 100%（扩充样本） |
| M04 | 结构查询 1000 节点的 p95 延迟 | ≤200 ms（指定测试机） | ≤150 ms（指定测试机） |
| M05 | 验证报告包括可定位日志/测试 ID 的比例 | 100% | 100% |
| M06 | 新手从样例创建到完成可玩的修改 | ≤30 分钟（实测） | ≤20 分钟（实测） |
| M07 | 典型样例的 CI 稳定通过率 | ≥95%（最近 20 次） | ≥99%（最近 100 次） |

指标的硬件、测试集、网络与预算固定于 [VERIFICATION.md](docs/VERIFICATION.md)；不要用未披露的手动干预冒充 Agent 成功。

### 2.3 目标用户与 JTBD

| 用户 | 核心任务 | 首要价值 |
|---|---|---|
| U1 独立游戏开发者 | 快速做出可运行的小玩法原型 | 更少样板代码；可逆变更 |
| U2 AI Agent / Coding Agent 开发者 | 通过可调用工具自动化修改场景 | 稳定接口、审计、可测 |
| U3 游戏技术/教学研究者 | 学习引擎、Agent、自动测试 | 简洁可读的 Python 核心 |
| U4 小型美术/策划团队 | 批量制作关卡/调整参数 | 结构化资产、编辑器与验证 |

**优先级**：U2 + U1；U3 是自然用户；多人团队平台不是首期目标。

## 3. 核心用户故事与使用场景

### UC-01 从自然语言创建玩法（P4）
1. 用户给出明确需求和约束（角色、移动、障碍、终点、胜利条件）。
2. Agent 先读项目索引与场景快照，获取支持的节点类型、API Schema、已有规则。
3. Agent 生成计划，调用 `changeset.begin` 创建隔离变更空间。
4. Agent 分批执行类型化 `node.create`、`property.set`、`signal.connect`、`test.define`。
5. 调用 `changeset.validate`，发现问题时只修改未提交的变更集。
6. 调用 `preview.capture` 和 `test.run` 输出证据。
7. 人类批准；`changeset.commit` 成功后生成审计记录与回滚锚点。

验收：游戏可运行；目标行为测试通过；原有功能回归通过；无越权修改。

### UC-02 修改已有场景而不破坏其他功能（P2-P4）
“把现有玩家速度由 160 改为 220；不得修改敌人或场景资源。”

验收：定位目标稳定 Node ID；执行差异仅限允许的字段；两个 Agent 并发修改时避免静默覆盖；能精确撤销。

### UC-03 自动构建与修复关卡（P5）
“生成 3 个逐渐增加难度的关卡，每关有开始点、出口、可通行路线与奖励。”

验收：关卡元素满足 Schema；自动空间验证（路径可达、出生点不与障碍重叠）；随机种子固定；输出游戏快照与结构报告。

### UC-04 自动 QA / Playtest（P3）
“模拟玩家从起点向右移动 2 秒，检查是否拾取宝石，最终得分是否更新。”

验收：固定输入时间轴与随机种子、状态断言、帧/节点追踪、截图、报告。

### UC-05 Godot 工程适配（P6）
“查询 Godot 当前场景的 `Player` 与关联 `AnimationPlayer`，替换某个动画参数并验证场景加载。”

验收：受支持节点/属性可映射；不支持的属性返回 `UNSUPPORTED_CAPABILITY`；不直接绕过 Godot 引擎修改高风险内部二进制资源。

## 4. 已知实现基线及缺口

基线来源：仓库当前 `pyscene/`、示例和测试；2026-12-01 在当前容器运行 `python -m pytest -q` 得到 **12 passed**。这**不等于图形 UI/真实交互已验收**。

| 现有能力 | 当前状态 | 关键缺口 |
|---|---|---|
| Node/Node2D/SceneTree 生命周期 | 已有代码、单测 | 缺稳定 Node ID、路径语义与编辑器可用的类型元信息 |
| JSON SceneCodec v1 | 已有代码、单测 | 节点无 ID、无资源元数据、无自动迁移、保存非事务化 |
| Behavior 注册 | 已有 | 无静态分析/执行隔离/权限模型 |
| InputMap / Signal / AABB overlap | 已有基本功能 | 缺输入轨迹回放、游戏级断言、物理碰撞响应 |
| Pygame Renderer | 已有 | 缺截图工件、性能追踪、摄像机等 |
| 简易 SceneEditor | 已有 | 缺 Inspector、Undo、操作日志、冲突处理 |
| 自动化测试 | 12 个 Python 单测通过 | 缺 SDL 图形 E2E 与 CI 环境复现实验 |
| Agent API/MCP | 未实现 | 需从领域命令层建设，不直接把内部 Python 对象暴露出去 |
| Godot Adapter | 未实现 | 需 P6 适配层与契约测试 |

**继承规则**：保留原版 `ARCHITECTURE.md` 作为 v0.1 历史合同，不以未来规划伪装现成能力。

## 5. 功能需求（FR）

优先级：`P0=首个 Agent 闭环必备`、`P1=Beta 必备`、`P2=下一版本`。

| ID | 功能 | 优先级 | 阶段 | 可验证的完成定义 |
|---|---|---|---|---|
| FR-01 | 项目 Manifest / 稳定 ID | P0 | P1 | 改名/重排节点不改变 ID；工程重载后一致 |
| FR-02 | 版本化 SceneIR / Schema | P0 | P1 | 导入旧 v1；未知字段有明确错误；转换测试通过 |
| FR-03 | 场景查询与分页 | P0 | P1 | 按 ID/类型/标签/层级获取，结果可限量 |
| FR-04 | 节点/资源类型反射 | P0 | P1 | 属性类型、可编辑性、默认值、约束可查询 |
| FR-05 | 结构化命令 | P0 | P2 | 创建/删除/移动/修改/信号操作经统一校验 |
| FR-06 | ChangeSet / Dry Run / Diff | P0 | P2 | 未提交不污染原项目；可对比变更 |
| FR-07 | 乐观并发与幂等 | P0 | P2 | 旧修订拒绝、同一命令重复提交不重复生效 |
| FR-08 | Commit/Recover/Rollback | P0 | P2 | 单场景原子替换；中断恢复；多文件阶段性策略明示 |
| FR-09 | 结构/依赖验证 | P0 | P2-P3 | 循环依赖、丢失引用、非法类型均失败 |
| FR-10 | Headless Test Runner | P0 | P3 | 固定种子/时间步/输入回放可出具结果 |
| FR-11 | Screenshot / Trace Artifact | P0 | P3 | 截图、状态轨迹、日志由测试 ID 索引 |
| FR-12 | CLI 操作界面 | P0 | P3-P4 | `inspect/changeset/validate/test` 具版本化 JSON 输出 |
| FR-13 | MCP 工具适配 | P0 | P4 | 暴露精简工具与 Resources；权限区分读/写/执行 |
| FR-14 | 人类审批与差异审阅 | P0 | P4 | 高风险修改提交前需人类批准、审批可追踪 |
| FR-15 | 基础任务金标集 | P0 | P4 | 30 项可复现任务，含正确性测试与失败案例 |
| FR-16 | Asset UID / 依赖图 | P1 | P5 | 可查谁引用该资源、破坏性删除可阻断 |
| FR-17 | Prefab/场景实例与覆盖 | P1 | P5 | 继承/覆盖/重载规则有一致测试 |
| FR-18 | Editor Inspector / Undo | P1 | P5 | 人类与 Agent 操作走同一命令层，撤销一致 |
| FR-19 | Godot 适配器 | P1 | P6 | 有限 2D 子集实现契约与 E2E 测试 |
| FR-20 | 证据包与导出 | P1 | P7 | 变更、测试、截图、来源可归档用于 PR |
| FR-21 | Agent context pack | P1 | P5 | 增量查询/预算裁剪/版本化知识，避免全文塞入上下文 |
| FR-22 | 基本运行时统计 | P1 | P3/P7 | 帧率、模拟帧耗时、失败栈可机器读取 |
| FR-23 | 多 Agent 任务调度 | P2 | 后续 | 批任务分派与结果合并，非首期 |
| FR-24 | 3D / GPU shader / 高级物理 | P2 | 后续 | 不在本次承诺范围 |

## 6. 非功能需求（NFR）

| ID | 分类 | 规范 |
|---|---|---|
| NFR-01 | 兼容 | Python 3.10+；pygame-ce 2.x；适配层只针对明确支持并 CI 测试的 Godot 4 小版本 |
| NFR-02 | 性能 | CLI 结构查询 p95 目标见 M04；基于固定 1k 节点场景测量并记录硬件 |
| NFR-03 | 可重复性 | 固定 seed、fixed-step、输入轨迹、资源 hash；外部非确定因素需披露 |
| NFR-04 | 数据完整性 | 保存采用临时文件+fsync+原子替换（同文件系统）；多文件更新先用恢复日志再评估整体原子性 |
| NFR-05 | 版本演进 | IR/命令/工具协议分别版本化；迁移可重复执行；旧档不直接原地覆盖 |
| NFR-06 | 可观测 | 每次命令有 correlation_id/change_id/actor/时间/结果/错误码；敏感字段脱敏 |
| NFR-07 | 安全 | 默认只读；危险动作最小授权；工具输入/路径参数白名单；敏感资源不能自动外传 |
| NFR-08 | 失败恢复 | 变更前写检查点；失败不能留下半生效的已提交 Scene 文件 |
| NFR-09 | 可扩展 | Core/Domain 与 pygame/HTTP/MCP/Godot 解耦；领域操作可在无窗口测试 |
| NFR-10 | 无障碍/易用 | CLI 错误提供 ID/位置/修复指引；编辑器高风险操作显示具体差异 |
| NFR-11 | 隐私 | 项目内容默认本地，不默认上传远程模型/遥测；联网插件需显式授权 |
| NFR-12 | 许可合规 | 生成/导入资产记录来源、许可证及使用范围；不默认抓取无授权资源 |

## 7. Agent 开发者体验（A-DX）

### 7.1 工具面收敛

**不追求一次推出几百个 MCP 工具**。P4 第一批工具（约 12 个）覆盖发现、检查、修改、验证、审阅：

- 只读：`project.info`、`scene.inspect`、`scene.query`、`schema.describe`、`asset.references`
- 修改：`changeset.begin`、`changeset.apply`、`changeset.diff`、`changeset.validate`、`changeset.commit`、`changeset.rollback`
- 验证：`test.run`、`preview.capture`（实际工具数量按合并策略确定）

从 API 层看，`changeset.apply` 接受批量类型化操作，比暴露任意脚本执行更加安全可控。

### 7.2 三种结果类型

每次执行明确返回 `success`、`validation_failed` 或 `system_error`，附 `change_id`、问题路径、可重试性和 `artifact_refs`；工具请求使用 `expected_revision`、`idempotency_key`。

### 7.3 工具授权分级

- L0 Read：读取项目索引/结构/状态，无修改。
- L1 Staged Write：只修改隔离 ChangeSet，不能提交。
- L2 Commit：通过完整验证后提交，按项目策略审批。
- L3 Execute：运行项目脚本、导出、调用外部工具，默认禁止；单独沙箱或可信机器授权。

**安全边界**：可信开发者本地 Python 项目本身拥有代码执行能力；不能因为 JSON 采用白名单就宣称执行不可信游戏项目是安全的。

## 8. 编辑器体验需求

主布局：左侧 Scene Tree + 中央 Canvas/Play Preview + 右侧 Inspector + 底部 Console/Tests + 侧边 Agent Review。

关键交互：
- 点击节点可见稳定 ID、类型、属性、引用和脚本信息；
- Agent 创建的 ChangeSet 用颜色和图例区分新增/修改/删除；
- 选择一个命令可查看前置条件、修改字段、触发的校验项；
- `Preview` 运行隔离的临时场景，不隐式覆盖工作区；
- `Commit` 显示要求的人类审批，以及失败的测试；
- `Undo` 反向提交可审计命令，不能只是编辑器内部状态逆操作；
- 显示「AI 生成 / 人类修改 / 模板复用」来源，但不伪造产出来源。

**首期不做内置对话式大模型推理**：允许外部 Agent Host 通过 CLI/MCP 联动。

## 9. 数据模型与不可变规则

### 9.1 核心对象

`Project`、`Scene`、`Node`、`Behavior`、`Asset`、`AssetReference`、`ChangeSet`、`Command`、`ValidationRun`、`EvidenceArtifact`。

### 9.2 Invariants

1. Scene/Node/Asset 均有持久稳定 ID；重命名、调整层级不会改变 ID。
2. Node 图没有环；一个 Node 只有一个父对象；所有引用必须可定位或显式为可空弱引用。
3. 所有外部工具写入必须经 **CommandBus**，不能从 MCP 直接操作内部可变对象。
4. 编辑器和 Agent 共享相同的命令验证和审计机制。
5. `validate` 不改变真实工程；`commit` 只能提交已经验证过的相同 ChangeSet revision。
6. 不支持的后端节点/属性必须明确拒绝，不做静默近似。
7. 产物包含 engine_version、project_revision、scene_revision、schema_version、test_seed。
8. 截图只是辅助证据；逻辑正确性要有状态和行为断言。

技术规格见 [ARCHITECTURE_AGENT_NATIVE.md](docs/ARCHITECTURE_AGENT_NATIVE.md) 和 [AGENT_API.md](docs/AGENT_API.md)。

## 10. 范围与非目标

**P0-P4 聚焦**：桌面 2D、单机项目、Python、确定性可控测试、结构化场景、一个 Agent 操作工程、人工审批。

**P5-P8 扩展**：Prefab、资源依赖、Godot 4 2D 子集、更多验证/场景编辑功能、beta 发行。

**不做**：自研 3D Renderer、完整刚体物理替代、多人联机、商业插件商店、在线大模型订阅、无条件自主执行 Shell、全面复刻 Godot API、完全可重复的外部网络/声卡/GPU 环境。

## 11. 商业/社区策略（假设）

先开源引擎与 Agent 协议，使用公开 benchmark 建立信任和开发者生态。潜在增值方向为团队审阅、批量验证、CI 证据管理或受控云执行，但这些不进入 v0.8 功能承诺。

评估社区价值：每月活跃试玩项目数、样例完成率、协议第三方适配数、Issue 首次解决时间；避免以 star 数量替代产品使用价值。

## 12. 关键风险、停机条件

- **R1 缺乏显著差异**：若 P4 与“直接修改文件的通用 Coding Agent”相比，破坏率/修复成本没有改善，不继续扩工具规模，先重构验证与命令设计。
- **R2 双引擎过度抽象**：Godot 不做 1:1 转换；先验证小型 2D 子集，超出能力显式拒绝。
- **R3 代码执行安全**：项目脚本可任意执行 Python/GDScript；不提供“完全安全执行不可信项目”承诺。高风险动作启用隔离与人工批准。
- **R4 视觉质量误判**：图像相似度不能代替可玩性，必须搭配规则和轨迹断言。
- **R5 编辑器膨胀**：未形成可靠命令/场景模型前，不投入复杂 UI 框架。
- **R6 不稳定 Agent 成功率**：固定模型、工具版本、任务集和重试预算，否则成绩不可比。

## 13. 发布门槛与验收责任

- 产品：30/60 个黄金用例通过指定目标，演示从需求到完整验收报告。
- 引擎：生命周期、ID、序列化、命令幂等、恢复、回滚单测通过。
- 测试：无头执行、输入回放、状态断言、基础截图在 CI 可重现。
- 安全：工具越权测试、目录穿越测试、恶意资源测试必须全部拦截。
- 体验：首次使用说明、可运行 sample、错误恢复说明完成。
- 发布：所有指标附真实基准机和测试命令；尚未实现或未验证的能力有明确标识。

## 14. 外部事实与参考

1. pygame-ce display/documentation — https://pyga.me/docs/ref/display.html
2. Godot EditorPlugin — https://docs.godotengine.org/en/stable/classes/class_editorplugin.html
3. Godot headless CLI — https://docs.godotengine.org/en/stable/tutorials/editor/command_line_tutorial.html
4. Godot PackedScene / Resource — https://docs.godotengine.org/en/stable/tutorials/scripting/resources.html
5. MCP 2026-07-28 spec announcement — https://blog.modelcontextprotocol.io/posts/2026-07-28/
6. Godot MCP community prior art — https://github.com/Sods2/godot-mcp ; https://github.com/hybridindie/godot-mcp

> 以上为设计依据，不表示已完成相关产品集成。详细路线、分工与验收请转到 [ROADMAP.md](ROADMAP.md)。
