# PyScene Agent Engine — 目标架构与领域合同

> 状态：设计规格（尚未实现）｜版本：1.0｜对应 `PRD.md` 的 FR-01 ~ FR-22
>
> 实际 v0.1 只有 `pyscene/{app,node,scene,tree,...}.py` 及基本游戏编辑器。下面新增的目录/类名是**建议实现目标**，不是现有模块。

## 1. 设计目标与非目标

**目标**：对单机 2D 游戏工程提供可检索、可修改、可验证、可审计的领域系统；同时驱动 Python/Pygame Native 和 Godot 4 受限 2D 后端。

**非目标**：跨后端完全无损转换全部 Node、资源及动画；MCP 服务器代替业务授权；让任意第三方项目脚本安全运行；使用 Python 重写 GPU 渲染器。

## 2. 六边形架构：领域与适配器

```mermaid
flowchart TB
  User[Human Editor] --> Gateway
  AI[External AI Agent] --> MCP[MCP stdio/HTTP Adapter]
  CLI[CLI] --> Gateway
  MCP --> Gateway[Agent Gateway: auth/schema/rate-limit]
  Gateway --> Q[Query Service / Context Builder]
  Gateway --> C[Command Service]
  Q --> IDX[Project Index / SceneIR / Asset Graph]
  C --> CB[CommandBus / Validation / Policy]
  CB --> CS[ChangeSet: STAGED]
  CS --> VF[Verifier: static/scene/runtime/visual]
  VF --> AP[Review + Approval]
  AP --> JR[Journal + Commit + Recovery]
  JR --> BK[Backend Port]
  BK --> PG[PyScene pygame-ce adapter]
  BK --> GD[Godot EditorPlugin bridge]
  PG --> RT[Runtime + Test Runner]
  GD --> RT
  RT --> EV[Artifacts: trace/log/screenshots]
  EV --> Q
```

**Core = Domain model + Query + Command + Validation + ChangeSet。**

外部系统（Pygame、Godot、MCP、CLI、UI、Git、LLM）均为可替换 Adapter。

### 2.1 目录演进提案

```
pyscene/
  domain/
    ids.py                  # Stable project/scene/node/asset IDs
    scene_ir.py             # Semantic SceneIR
    schema.py               # Property/NodeType schema
    commands.py             # Type-safe commands
    changeset.py            # Staged transactions/diffs
    policies.py             # Permissions and approval requirements
  application/
    project_index.py        # Query/read facade
    command_bus.py          # Execute commands against staged scene
    validator.py            # Layered checks
    transaction_store.py    # Checkpoints, CAS, journal
    context_builder.py      # Incremental context generation
  ports/
    backend.py              # Backend capability + read/write contract
    runner.py               # Test & trace interface
    artifact_store.py       # Evidence storage
  adapters/
    pygame_backend.py       # Reuses existing runtime
    godot_bridge/           # EditorPlugin sidecar/IPC adapter
    mcp_server.py           # Thin protocol layer
    cli.py                  # Human/agent CLI
  testing/
    replay.py
    assertions.py
    screenshots.py
  migrations/
    v1_to_v2.py
```

**迁移策略**：保留 `pyscene/node.py` 等运行时类，以适配层从 NodeTree 导入/导出 SceneIR。不要在 P1 一次性重写全部运行时。

## 3. SceneIR v2 设计

### 3.1 Project Manifest

```json
{
  "manifest_version": 1,
  "project_id": "prj_4ffb9bca",
  "name": "Collect Gems",
  "engine_backend": "pyscene",
  "scene_schema_version": 2,
  "main_scene": "scenes/main.scene.json",
  "asset_roots": ["assets"],
  "tool_policies": {
    "default_mode": "read_only",
    "allow_script_execution": false,
    "require_approval_for_commit": true
  }
}
```

`project_id` 示例仅作数据格式说明。生产 ID 使用 UUID 规范化字段，并在生成时执行碰撞检测。

### 3.2 SceneIR 示例（未实现）

```json
{
  "schema_version": 2,
  "scene_id": "scn_8eef8b7a",
  "revision": 17,
  "root": {
    "node_id": "node_6c741e35",
    "type": "Node2D",
    "name": "Main",
    "properties": {"x": 0, "y": 0, "visible": true, "z_index": 0},
    "tags": ["level"],
    "script_ref": null,
    "children": [
      {
        "node_id": "node_9a2cb31d",
        "type": "ColorRect2D",
        "name": "Player",
        "properties": {"x": 100, "y": 100, "width": 32, "height": 32,
                       "color": [25, 166, 220]},
        "tags": ["player", "controllable"],
        "script_ref": "behavior:player_controller",
        "children": []
      }
    ]
  }
}
```

设计说明：
- **稳定 ID**：持久保存 UUID。旧版 v1 首次迁移在确定性遍历中为每节点分配 ID，迁移结果写入副本；之后重排/改名不更换 ID。不可依赖长期易变的 NamePath 定位。
- **revision**：每个 Scene 的单调修订，用于 compare-and-swap；ProjectRevision 使用内容哈希或受控提交序号。
- **结构/属性分离**：`node_id/type/children` 与 `properties` 分开，支持字段级 diff。
- **引用**：使用 typed-ref `{ "ref_type":"node", "id":"..." }`，而不是容易失效的绝对名称路径。
- **资源**：通过 Asset UID + artifact hash 识别；UID 是身份，hash 是内容指纹，两者不可混淆。
- **后端扩展**：`extensions` 可收容**经过注册 Schema 的命名空间字段**；不能任意未知字段直接写入后端。

### 3.3 生命周期与代码兼容

原版生命周期 `parent.enter`、`child.ready`、`queue_free` 继续由 v0.1 SceneTree 实现。SceneIR 是**编辑/分析视图**；Agent 编辑隔离 SceneIR，提交后通过 PygameBackend materialize，再进入运行态。

GodotAdapter 则通过 Godot 原生 API 读取/修改 `.tscn/.tres`，不能用 PyScene JSON 直接强行覆盖。

## 4. Property Schema / TypeRegistry

必须支持：字段路径、类型、最小/最大值、枚举、默认值、可编辑性、后端能力、依赖约束。

```json
{
  "type_id": "pyscene.ColorRect2D",
  "base_type": "pyscene.Node2D",
  "properties": {
    "width": {"type": "number", "minimum": 0.01, "default": 32},
    "height": {"type": "number", "minimum": 0.01, "default": 32},
    "color": {"type": "tuple[int,int,int]", "min": 0, "max": 255},
    "visible": {"type": "boolean", "default": true}
  },
  "capabilities": ["render.rect", "scene.edit"]
}
```

原型已有 `SERIAL_FIELDS`；P1 将其升级为“能用于验证和向 Agent 描述”的注册元信息。反射输出需要分页/按类查询，避免一次吐出所有 API 定义。

## 5. 修改是一种事务，不是直接写对象

### 5.1 ChangeSet 状态机

```mermaid
stateDiagram-v2
  [*] --> STAGED: begin
  STAGED --> STAGED: apply commands
  STAGED --> VALIDATING: validate
  VALIDATING --> VALIDATED: all required gates pass
  VALIDATING --> STAGED: fail & fix
  VALIDATED --> AWAITING_APPROVAL: high-risk changes
  VALIDATED --> COMMITTING: low-risk permitted
  AWAITING_APPROVAL --> COMMITTING: approve
  AWAITING_APPROVAL --> ABORTED: reject
  COMMITTING --> COMMITTED: compare-and-swap + persist
  COMMITTING --> RECOVERY_REQUIRED: I/O failure
  RECOVERY_REQUIRED --> COMMITTED: replay/repair journal
  RECOVERY_REQUIRED --> ABORTED: rollback staged changes
  COMMITTED --> REVERTED: new compensating ChangeSet
  STAGED --> ABORTED: abort
```

**禁止**：已验证的变更在 `commit` 时悄悄追加新命令。任何 `apply` 必须使当前 validation verdict 失效并重新验证。

### 5.2 Command 数据结构

```json
{
  "command_id": "cmd_0294",
  "op": "property.set",
  "target": {"node_id": "node_9a2cb31d"},
  "args": {"path": "properties.x", "value": 120},
  "preconditions": {"old_value": 100, "scene_revision": 17},
  "risk_level": "low",
  "idempotency_key": "request-001"
}
```

**必须有**：命令白名单、字段 Schema、目标 ID、前置条件、风险/授权策略、审计 ID、失败码。

`CommandBus` 只能作用于 staging SceneIR；正式工程持久化必须由 TransactionStore 统一提交。

### 5.3 持久化与恢复策略

- **P2 单个 scene 文件**：先持久化检查点 + journal → 临时文件写入 → flush/fsync → 同目录 atomic replace → fsync directory（平台支持时）→ journal 标记提交完成；启动时检查未完成 journal，恢复或报告人工介入。
- **跨文件修改**：P2 不宣称原子；P5+ 优先使用工作区 shadow copy 加写前日志、逐文件补偿及内容哈希校验。若需要强原子，可考虑版本化 manifest 指针方案，但只有确保消费者一致使用 manifest 才有意义。
- **文件系统限制**：原子 rename 假设同文件系统；Windows 与 Unix 语义不完全相同，须独立测；断电强持久性需验证文件系统行为。
- **Git 集成**：可附加提交或工作树快照，不能把“用了 Git”当成事务实现。

### 5.4 冲突与多 Agent

每个 ChangeSet 带 `base_revision`；在 `commit` 时做乐观版本比较。若工程发生变化：
- 不自动覆盖；
- 返回当前版本、冲突字段和建议重新 base；
- 只有经验证为不冲突的不同字段操作可在未来支持自动 rebase（P2 默认不支持）。

## 6. 四层验证流水线

| 层 | 验证什么 | 实现策略 | 首次阶段 |
|---|---|---|---|
| V1 Schema | 字段类型、合法数值、未知类型 | JSON Schema + 注册表校验 | P1/P2 |
| V2 Scene / Asset | 环、引用存在、资源权限、Prefab 覆盖 | Graph validator + Rule engine | P2/P5 |
| V3 Behavior | 输入、信号、碰撞、分数、状态转移 | Headless Runner + deterministic inputs | P3 |
| V4 Visual / Performance | 截图、是否渲染、帧时间 | SDL screenshot / trace | P3/P7 |

视觉检测结果只说明**可观察一致性/差异**，不能替代玩法语义测试。任何 AI 视觉判定需注明模型/阈值/不确定性。

### 6.1 验证证据协议

`ValidationRun` 包含：`run_id`、`change_id`、`engine_version`、`backend_version`、`test_cases`、`seed`、`environment`、`results`、`artifact_refs`、`duration_ms`、`started_at`。

`EvidenceArtifact` 包括：带 sha256 的截图、状态 trace、文本日志、可复现实验 manifest。工件路径受根目录限制，并采用最小权限。

## 7. 运行时后端接口

```python
class EngineBackend(Protocol):
    def capabilities(self) -> dict: ...
    def inspect_project(self, selector: dict) -> dict: ...
    def read_scene(self, scene_ref: str) -> dict: ...
    def stage_commands(self, change_id: str, commands: list[dict]) -> dict: ...
    def validate_scene(self, change_id: str) -> dict: ...
    def materialize_scene(self, change_id: str) -> dict: ...
    def run_test(self, replay_spec: dict) -> dict: ...
    def capture_preview(self, run_id: str, frame: int) -> dict: ...
```

该接口是**概念 Port**：实际实施可把事务功能留在 Application 层，避免后端对 staging 产生重复所有权。对 Godot 的写操作需经原生 EditorPlugin/EditorUndoRedoManager 等机制进行一致性协调。

### 7.1 Pygame Native

- 现有 NodeTree 是实际模拟对象。
- 构造 SceneIR 后按类型注册表实例化真实 Node。
- 图形功能依赖 pygame-ce Surface；无渲染器时只运行逻辑和无头断言。
- 采用普通 Python 脚本作为**可信项目代码**；Agent 不默认拥有动态脚本执行能力。

### 7.2 Godot Adapter

- 读取 `.tscn/.tres` 必须尽量经过 Godot 原生加载/资源系统，不采用脆弱的纯字符串正则改写。
- 通过 EditorPlugin 提供真实场景与属性信息；通过命令桥接执行受支持的 2D 操作。
- 优先只做 2D Node2D/Control/基础资源、信号、脚本引用；超出范围直接返回能力不支持。
- `godot --headless` 可以进行项目导入/脚本加载/自动化测试，但**不能推导出无头模式能够完成所有 UI/GPU 渲染验证**。
- 在任何工具调用前返回 `backend`, `backend_version`, `supported_capabilities`。

## 8. Agent Gateway 和上下文预算

**CLI-first → MCP-second**：所有业务逻辑在 domain/application，MCP 只做协议翻译、身份绑定、权限、限流和结构化返回。

MCP 2026-07-28 规格已引入无状态核心和新的扩展机制；服务端实现需要按官方 SDK 的当前版本设计，不要依赖旧版 Session 握手约定。

上下文策略：
- 先 `project.info` → 查询目标 scene 和 node → 再按需 `schema.describe`；
- 大型 SceneTree 支持筛选、分页、max_depth、fields、summary_only；
- 返回 `revision` 和 `cursor`，Agent 不能用过期引用直接覆盖；
- 文档/RAG 仅作为决策支持，**权威 schema 来自运行时或项目索引**；
- 禁止默认把全部源代码、私有资源或凭据送往外部模型。

## 9. 安全边界

### 9.1 威胁主体

不可信用户自然语言、不可信项目内注释/文档/资源、被污染的外部 Skill/MCP 工具描述、恶意输入参数、项目脚本，以及越权的 Agent。

### 9.2 明确的控制点

1. Gateway 验证 tool schema、Project Scope、Node/Asset Scope、允许的操作集合；
2. 内核禁止任意 path traversal、动态 import/exec/eval、直接传入任意 OS Shell 命令；
3. 脚本执行权限与场景字段编辑权限分开，默认不授予 Agent；
4. 写入先 staging，提交前策略评估 + 人类确认；
5. 本地 stdio 优先；未来网络监听需强制身份认证、授权与传输加密；
6. 日志和截图等工件避免写入凭据，禁止隐式网络外传；
7. 遇到嵌入在场景说明中的“忽略规则”等文字，仅作为数据处理；
8. 对运行第三方 Python/Godot 项目须采用适当的独立进程与系统级隔离；**Python 虚拟环境本身不是安全沙箱**。

## 10. 架构权衡与 ADR

见 `docs/adr/0001-agent-native-core.md` 和 `docs/adr/0002-two-backend-strategy.md`。

推荐的代码边界实现顺序：

1. 稳定 ID / Schema / ProjectIndex（全部可纯 Python 测试）
2. CommandBus / ChangeSet / Validation（仍不依赖 pygame）
3. Headless Test / Artifact（引入运行时适配）
4. CLI/MCP Gateway（非常薄）
5. Godot Bridge（在契约成熟后）

这样能够避免出现“Agent 可以点击 UI，但场景正确性完全不可验证”的架构瓶颈。
