# PyScene Agent Engine — 24 周工程路线图与阶段性实施方案

> 版本：1.0.0｜状态：计划，不是已完成的开发记录｜依据：[PRD.md](PRD.md)｜更新：2026-12-01
>
> **工期说明**：以下为 2 名全职工程师（A：Python/领域内核；B：编辑器/运行时/Godot）+ 0.25 QA/技术产品投入、每周 5 天的**估算**。图形平台、Agent SDK、模型和 CI 环境可能改变工期；并非自动执行的日程或交付承诺。

## 1. 阶段总览与关键决策

| Phase | 时间预算 | 版本标签 | 目标 | 阶段性输出 | 进入下一阶段的 Gate |
|---|---|---|---|---|---|
| P0 | W1 | 基线修复 | 确认 v0.1 可运行和可信的测试基线 | 现状审计、CI、SDL smoke | G0：有可复现的启动/失败证据 |
| P1 | W2-4 | v0.2 | Project/Scene/Node 稳定语义层 | SceneIR v2、UID、Schema、迁移、查询 | G1：序列化与 ID 不变性通过 |
| P2 | W5-7 | v0.3 | Agent 安全编辑基础 | CommandBus、ChangeSet、Diff、提交恢复 | G2：可逆写入、拒绝冲突 |
| P3 | W8-10 | v0.4 | 可验证游戏执行 | Headless CLI、Trace、Replay、截图 | G3：CI 重放可复现 |
| P4 | W11-13 | v0.5 Alpha | 第一个完整 Agent Loop | MCP/CLI、权限、人工审批、30 黄金任务 | G4：自动任务闭环与对照评测 |
| P5 | W14-16 | v0.6 | 内容/资产生产能力 | Asset Graph、Prefab、Inspector、上下文包 | G5：批量内容改动无悬挂引用 |
| P6 | W17-20 | v0.7 | 与 Godot 后端连接 | Godot 4 2D bridge + 能力矩阵 | G6：受支持合同两后端通过 |
| P7 | W21-22 | v0.8 RC | 安全、性能与基准验证 | 60 黄金任务、攻防测试、性能报告 | G7：达到 Beta 发布阈值 |
| P8 | W23-24 | v0.8 Beta | 对外体验与文档交付 | 示例、教程、打包、beta release | G8：新手成功完成完整闭环 |

**紧急优先顺序**：`P0→P1→P2→P3→P4` 是关键路径；不要提前把大量时间投入 Godot、3D、图片生成器或聊天 UI。

```mermaid
flowchart LR
  B[P0 基线] --> IR[P1 SceneIR/UID]
  IR --> TX[P2 事务变更]
  TX --> QA[P3 可重复验证]
  QA --> AG[P4 Agent API Alpha]
  AG --> AS[P5 资产与编辑器]
  AG --> GD[P6 Godot Adapter]
  AS --> RC[P7 Beta 验证]
  GD --> RC
  RC --> REL[P8 Beta 发布]
```

## 2. 每阶段需求、任务、交付物与验收

### P0｜W1｜确认现有 MVP 不制造假基线

**输入**：现有 12 条单元测试、Pygame Demo、`ARCHITECTURE.md`。

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P0-01 | 校核现有测试与代码模块 | A | `docs/BASELINE_AUDIT.md` | 记录测试命令及版本，当前 12 条全部保留 |
| P0-02 | 配置跨平台 CI 和固定依赖 | B | GitHub Actions、依赖锁定策略 | Linux headless test green；失败有可下载日志 |
| P0-03 | SDL dummy / 真实窗口 smoke | B | `tests/e2e/test_editor.py` | F5 Play/Stop、保存/重载及退出可复现；桌面平台人工补验 |
| P0-04 | PR 模板、版本规则、DoD | A | `CONTRIBUTING.md`、CI gate | PR 必须注明测试、截图/日志和不支持的功能 |

**G0 通过条件**：可复现实验环境；12 条已有核心测试不回退；SDL smoke 在适配机器通过。若 GUI 依赖不可用，明确 BLOCKED 而不是假定通过。

### P1｜W2-4｜SceneIR v2 + 稳定引用

核心目标：把场景从“临时 Python 树”提升到“可编排、可检索、可版本控制的工程模型”。

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P1-01 | Project Manifest（project_id、engine/schema version） | A | `project.pyscene.json` | project_id 持久化 |
| P1-02 | SceneIR v2（node_id、scene_id、type、props、children） | A | `pyscene/domain/scene_ir.py` | 节点重命名/重排后 ID 不变 |
| P1-03 | v1→v2 无损迁移器（带备份） | A | `pyscene/migrations/` | 100 个生成场景迁移后结构语义等价 |
| P1-04 | TypeRegistry / PropertySchema | B | `pyscene/schema/` | 类型/合法值/字段约束可发现，非法值拒绝 |
| P1-05 | 查询 API（ID/type/tag/path、分页） | B | `ProjectIndex` | 按稳定 ID 可定位，查询不需载入全部纹理 |
| P1-06 | SceneIR 不变式与基准 | A | property-based / 单元测试 | 原有 12 条 + 新增 ≥30 条测试全部绿 |

**G1**：100 个生成场景往返成功；ID/引用稳定；无重复 ID；不可识别类型/非法属性被拒绝；完成 migration 文档。**暂不做**：引擎全类反射或复刻 Godot 节点树。

### P2｜W5-7｜命令系统、事务、审计、冲突

这是整款产品差异化最高的阶段。

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P2-01 | `Command` 数据模型和白名单操作 | A | create/delete/reparent/set/connect | 所有写操作统一校验前提与权限 |
| P2-02 | 隔离的 ChangeSet / Dry Run | A | staging workspace | `validate` 无正式工程副作用 |
| P2-03 | 结构化 Diff、逆操作与审计记录 | B | ChangeSet diff / audit JSONL | 记录目标 ID、旧值、新值、操作者 |
| P2-04 | revision 乐观锁、幂等重放 | A | CAS / idempotency store | 旧版本提交 `CONFLICT`；重试无双重写 |
| P2-05 | 单场景原子保存/中断恢复 | B | temp+fsync+rename、journal | 模拟 crash 后不出现损坏的已提交场景 |
| P2-06 | 属性/引用/权限门禁 | A | validator pipeline | 非法图/路径/权限不能提交 |
| P2-07 | 故障注入回归测试 | B | 失败恢复 suite | 100 组命令随机序列不破坏不变量 |

**G2**：以单个 Scene 文件为单位可验证提交/回滚；支持在 crash 后恢复；并发冲突是显式错误；批量跨文件事务依赖后续日志补偿机制，**不宣称具有多文件系统级原子性**。

### P3｜W8-10｜验证优先的运行与测试系统

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P3-01 | `pyscene test --headless` CLI | B | test runner | CI 无显示器仍可执行逻辑测试 |
| P3-02 | 固定 seed/时钟/输入轨迹 | A | `ReplaySpec` | 同版本、同环境重放状态轨迹相同 |
| P3-03 | 运行时断言 DSL | A | `assert_node`, `assert_signal`, `assert_position` | 测试失败定位 step、node_id、实际/期望 |
| P3-04 | Screenshot、日志与 Trace | B | EvidenceArtifact | 每次验证有 run_id、产物路径和摘要 |
| P3-05 | SDL/渲染 smoke 和快照对比 | B | 可重复截图对比 | 图像测试注明容差、平台与字体差异 |
| P3-06 | `test.run` 机器可读 JSON 结果 | A | CLI contract | Agent 无须解析控制台人类文本 |

**G3**：固定同一运行环境/资源/输入至少连续 50 次重放得到一致的声明式状态断言；截图不以逐像素完全相同为强制，测试报告包含环境差异；逻辑失败可复现。

### P4｜W11-13｜Agent Gateway/MCP 与首次完整闭环

**Implementation status (2026-12-01):** P4 Alpha read/preview MCP merged; P4 Beta slice 1 adds host-only exact-diff approval, Trace v2 provenance and selected P2 crash/disk-race tests. Full G4 remains **NOT PASSED** pending isolated untrusted-script execution, durable approvals, editor write-path unification and 30 golden Agent benchmarks. See [P4_BETA_TRUSTED_REVIEW](docs/P4_BETA_TRUSTED_REVIEW.md).

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P4-01 | Domain Service 与 CLI adapter | A | 无模型依赖的 `pyscene` CLI | 同一命令语义在 CLI 和 MCP 一致 |
| P4-02 | MCP tool/resource adapter | A | stdio MCP Server | 读/写/执行 scopes 正确；工具 schema 可发现 |
| P4-03 | 人类批准 & 提交操作界面 | B | approval UI/CLI | 默认拒绝无授权提交；审计含审批 ID |
| P4-04 | ContextPack 精简查询 & token budget | A | `context.bundle` | 1000 节点工程不需全量 dump 进入上下文 |
| P4-05 | 30 项黄金任务集 + 对照组 | B+QA | `benchmarks/agent_tasks/` | 指定模型/预算/种子可复跑 |
| P4-06 | 完整 Agent Loop 示例 | A+B | `examples/agent_build_level/` | inspect→stage→validate→test→approve→commit→rollback |
| P4-07 | 安全红队基础样本 | A | 目录逃逸、越权、注入样本 | 不可信场景文本不能提升工具权限 |

**G4**：30 题固定任务集在固定重试预算内完整通过率目标 ≥70%；命令与证明链可审计；不经审批的高风险提交受阻。若相对于直接编辑文件的对照组没有明显改善，停止功能扩张、优先重构。

### P5｜W14-16｜内容生产工作流 + 可视编辑器

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P5-01 | Asset UID 与依赖图 | A | AssetIndex / ref graph | 删除被引用资产前阻断或显式展示影响范围 |
| P5-02 | Prefab 实例、覆盖与依赖规则 | A | Prefab/SceneInstance | 源模板变化不抹除实例覆盖，冲突可检测 |
| P5-03 | Inspector 基于 Schema 的属性编辑 | B | Editor Inspector v1 | 人类编辑也经过 CommandBus |
| P5-04 | Undo/Redo 和变化预览 | B | Review UI | 重放/撤销不破坏现有节点 ID |
| P5-05 | Level Generator 示例（模板式） | A | 3 个关卡任务 | 可达性/障碍/拾取检查通过 |
| P5-06 | Script/RAG 版本化上下文 | A | context build/test | 仅索引可信文档；引用可定位版本 |

**G5**：资产引用可检索；Prefab 结构一致；人类与 Agent 修改走同一事务/验证通道；无悬挂引用样例；编辑器变更可回滚。

### P6｜W17-20｜Godot 4 后端适配（受限子集）

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P6-01 | 引擎能力矩阵与 Backend Port | A | `capabilities.json` | 不支持功能返回 `UNSUPPORTED_CAPABILITY` |
| P6-02 | Godot EditorPlugin/bridge | B | `addons/pyscene_agent/` | 可获取真实当前场景、节点、资源元数据 |
| P6-03 | Godot 2D 变更的安全应用 | B | Node2D/Sprite2D 等子集 | 通过 Godot API 写入，支持撤销/保存校验 |
| P6-04 | Godot headless scene check/test | B | 适配 CLI、CI job | 运行引擎原生场景加载和脚本验证 |
| P6-05 | Cross-backend contract tests | A | BackendContract suite | 同语义操作各自正确；不强求序列化完全一致 |
| P6-06 | 现有 Godot MCP 方案对比与兼容 | A | 竞品矩阵/能力差异 | 不重复已有工具数量，专注事务与验证 |

**G6**：Godot 4 **明确钉住的受支持版本**可加载、读取、添加/改属性、保存和 headless 验证；至少 10 条 backend 合同双路通过；不支持模块拒绝而非伪成功。

### P7｜W21-22｜Beta 发行前严肃验收

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P7-01 | 扩增到 60 黄金任务与失败分类 | QA+A | 评估集和对照结果 | pass/fail 可解释且可复跑 |
| P7-02 | 多种异常注入/安全测试 | A | 安全报告 | 权限/路径/脚本执行闸口无已知高危缺口 |
| P7-03 | 1k 节点索引/工具性能压测 | A | benchmark report | p95 ≤150ms（指定基准机）或解释不达标 |
| P7-04 | 兼容/文档/安装/许可证审查 | B | beta checklist | Win/Linux/macOS 测试矩阵或标明缺口 |

**G7**：60 题目标 ≥85%；所有声明成功有证据；结构操作、回滚、恢复、权限测试通过；性能基线公开。**任何安全阻断项未修复则不得标 Beta Ready**。

### P8｜W23-24｜Beta 发布与用户验证

| 任务 ID | 任务 | Owner | 明确产物 | 验收 |
|---|---|---|---|---|
| P8-01 | 三个模板游戏 | B | Collect Gems / Platformer / TopDown | 均可 inspect→edit→test→review |
| P8-02 | 用户教程和 Agent Skill 文档 | A | Quickstart / MCP setup / examples | 新手从空项目走通一次闭环 |
| P8-03 | 公开测试证据与 Beta tag | A+B | Release、changelog、artifact | 标注 supported、experimental、blocked |
| P8-04 | ≥5 位目标用户可用性访谈 | QA | 观察报告/后续 backlog | 统计首任务完成率、错误点，不当成抽样总体 |

**G8**：Beta release 以仓库 tag、可运行示例、自动化报告、兼容性矩阵与已知限制为准；不以一张漂亮的演示视频代替测试。

## 3. 迭代节奏：12 个双周 Sprint + 1 周基线穿插

为了避免路线图只有大阶段，落地时用如下具体节奏，按优先级拉取任务（允许根据阻塞调整）。

| Sprint | 周 | 主线 | 演示或可审阅里程碑 |
|---|---|---|---|
| S0 | W1 | P0 CI 与基线 | 可复制的 baseline test & smoke |
| S1 | W2-3 | P1 UID/Schema/SceneIR | 场景重排后 ID 保持 |
| S2 | W4-5 | P1 迁移/查询 + P2 CommandBus | v1→v2、dry-run CLI |
| S3 | W6-7 | P2 事务/恢复/冲突 | 故障注入与可逆 ChangeSet |
| S4 | W8-9 | P3 Replay/Runner | 自动执行拾取任务 |
| S5 | W10-11 | P3 Evidence + P4 CLI/MCP | Agent 查询与测试读取 |
| S6 | W12-13 | P4 30 金标/审批/对照 | Alpha 完整闭环 |
| S7 | W14-15 | P5 Asset Graph/Prefab | 可批量创建多关卡 |
| S8 | W16-17 | P5 Inspector + P6 Backend Port | 人机共享命令层 |
| S9 | W18-19 | P6 Godot bridge/读写 | Godot 场景操作演示 |
| S10 | W20-21 | P6 合同 + P7 Benchmark | 双后端契约测试 |
| S11 | W22-23 | P7 安全回归 + P8 Release prep | 发布候选报告 |
| S12 | W24 | P8 Beta 文档与试用 | Beta release gate |

> 以上是排程视图；任务的技术定义以 P0–P8 为准。Sprint 不是“每两周无条件完成”的承诺。

## 4. 研发组织与工程工作流

### 4.1 模块归属

- **A / Engine & Agent Infra**：SceneIR、Schema、ChangeSet、Index、CommandBus、MCP、Trace、Benchmark。
- **B / Runtime & Editor**：Pygame Runtime、Editor、截图、SDL E2E、Godot Adapter、交互体验。
- **QA/产品（兼职）**：黄金任务、验收数据、发布门槛、可用性观察。

### 4.2 每个 PR 的 Definition of Done

1. 链接需求号 `FR-*` 和任务号 `P*-*`。
2. 提供原有/新增测试和成功结果；缺少 GUI 实测必须标为 BLOCKED。
3. 数据模型变更包含迁移说明、旧数据兼容与 schema 版本。
4. 涉及 Agent 工具必须包含错误码、鉴权、幂等与拒绝样例。
5. 更新相关文档、使用示例、CHANGELOG。
6. CI 全绿、静态检查无新增 blocker；重大安全变更至少另一人审阅。
7. 不自动发布未完成安全门禁的新接口。

### 4.3 每个阶段的 Release Gate

- `gate check` 脚本运行测试、schema/migration smoke、契约测试、验证与证据汇总；
- 门槛是 **PASS / FAIL / BLOCKED**，不能把 `NOT_RUN` 记为 PASS；
- 如 Gx 不通过，不能并行宣布进入“已经完成”的 Gx+1；可以进行不依赖的研究与原型，不做 release 宣称。

## 5. 风险与优先级矩阵

| 风险 | 概率/影响（定性） | 早期信号 | 缓解 | Kill/Pivot 条件 |
|---|---|---|---|---|
| 直接文件编辑已经够好 | 高/高 | Alpha 优势不明显 | A/B 对照 | G4 不显著改善损坏率/修复成本，缩小至验证平台 |
| 双后端范围膨胀 | 高/高 | 抽象层出现大量 Godot 特例 | 明确 capability matrix | G6 支持子集成本超标，暂停 Godot 写入只保留只读 |
| Python 运行时安全 | 中/高 | 不可信脚本通过工具链执行 | 执行隔离、审批 | 安全回归存在路径/执行逃逸则禁止 beta |
| GUI E2E 脆弱 | 高/中 | CI 截图反复波动 | 状态断言主导、截图辅助 | 不把像素偏差算功能失败 |
| 场景迁移损坏旧项目 | 中/高 | 实例 ID 变化、引用丢失 | 备份、迁移前后 hash & diff | 不能保证向前迁移则冻结 schema |
| 无法复现的 Agent 成功率 | 高/高 | 模型/工具不断变 | pinned env、固定预算 | 无可复跑证据不发布成绩 |
| UI 投入过早 | 中/中 | Inspector 比 CommandBus 更复杂 | Editor 技术债限额 | 未达 G2 前拒绝大规模 UI 改造 |

## 6. 当前开始时最先拆出的 10 个 GitHub Issue

依赖严格按以下顺序控制：

1. `P0-01` 固化 v0.1 baseline 与现存 12 条测试。
2. `P0-02` 引入 Python 版本矩阵、固定依赖、CLI CI。
3. `P0-03` 为现有 pygame 编辑器建立可复现 smoke 测试。
4. `P1-01` 定义 Project Manifest / Node ID 生成规范。
5. `P1-02` 定义 SceneIR v2 schema、NodeID 和 SceneID。
6. `P1-03` 编写 v1→v2 迁移器（强制备份）。
7. `P1-04` 从 `SERIAL_FIELDS` 扩展为可查询属性 Schema。
8. `P1-05` 实现可分页的 read-only ProjectIndex。
9. `P2-01` 实现 domain `Command` 类型 + CommandBus。
10. `P2-02` 实现 ChangeSet staging 和 diff（先不允许提交）。

其中 1–3 的完成是里程碑起点，不因既有单元测试通过而自动视为全部结束。

## 7. 路线图依赖假设与未来选项

- **必要先决**：版本化场景对象、稳定 ID、可恢复写入、声明式验证。
- **延迟决策**：物理引擎替换、3D、ECS、多人实时协作、游戏内 NPC LLM、完整 shader graph、Agent 任务市场。
- **可能的 v1.0 方向**：安全可信的资产生成流水线、跨项目 Skill 模板、游戏可玩性测试代理、团队协同审批；必须依据 Beta 实测重新定优先级。

## 8. 文档索引

- 产品目标、用户、范围和指标：[PRD.md](PRD.md)
- 结构与一致性合同：[docs/ARCHITECTURE_AGENT_NATIVE.md](docs/ARCHITECTURE_AGENT_NATIVE.md)
- 工具与错误合同：[docs/AGENT_API.md](docs/AGENT_API.md)
- 回归、基准、威胁模型：[docs/VERIFICATION.md](docs/VERIFICATION.md)
- 架构决策记录：[docs/adr/](docs/adr/)
