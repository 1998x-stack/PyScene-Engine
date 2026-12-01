# PyScene Agent Tool Protocol — v0.1 草案

> 适用 P4 Alpha。此文档描述**拟实现 API**，不代表现有 PyScene v0.1 已有 MCP 入口。
> 协议适配：CLI JSON 优先；MCP SDK 按 2026-07-28 版本开发。领域命令与 MCP wire format 分开版本化。

## 1. 设计原则

1. **只读优先**：初始 Agent 权限仅 `project:read`，写/执行分别授予。
2. **工具数量精简**：查询类按具体对象划分，写操作统一 `changeset.apply` 的 typed command array。
3. **每次返回 revision**：读取结果携带 `project_revision` 和 `scene_revision`；写操作显式带 `expected_revision`。
4. **可恢复与幂等**：请求携带 `idempotency_key`，重复操作不会重复创建节点。
5. **输出可审计**：任何改变状态的调用产生 `operation_id`、`change_id` 与结构化 diff。
6. **上下文开销可控**：分页、field projection、摘要模式和 `cursor`；拒绝无限深度展开。
7. **权限不靠 Agent 自述**：风险级别、授权和审批由受信任的 Gateway/Policy 决定。

## 2. 建议的工具目录

| Tool | 输入关键字段 | 输出关键字段 | 权限 | 阶段 |
|---|---|---|---|---|
| `project.info` | project_ref | metadata, capabilities, revision | read | P1/P4 |
| `scene.inspect` | scene_ref, depth, fields | SceneIR fragment, revision | read | P1/P4 |
| `scene.query` | filters, limit, cursor | nodes[], next_cursor | read | P1/P4 |
| `schema.describe` | type_id, backend | schema, supported_fields | read | P1/P4 |
| `asset.references` | asset_id | inbound/outbound refs | read | P5 |
| `changeset.begin` | project_ref, base_revision | change_id, status | stage | P2/P4 |
| `changeset.apply` | change_id, commands[], idempotency_key | applied[], errors[], revision | stage | P2/P4 |
| `changeset.diff` | change_id | additions/modifications/deletions | read | P2/P4 |
| `changeset.validate` | change_id, test_plan | verdict, report_refs | stage | P2/P4 |
| `changeset.commit` | change_id, expected_revision, approval_token | commit_id, new_revision | commit | P2/P4 |
| `changeset.rollback` | change_id or commit_id | status, inverse_change_id | commit | P2/P4 |
| `test.run` | test_spec or test_id, revision | run_id, assertions, artifacts | execute | P3/P4 |
| `preview.capture` | run_id, frame or step | screenshot_ref, metadata | execute | P3/P4 |

**能力发现**：MCP server 暴露工具及 Resources，BackendCapabilityMatrix 决定实际可用功能。`asset.references` 在 P5 之前不存在，Agent 不应假设所有工具都已上线。

## 3. 命令类型（Command Union）

| `op` | `target` | `args` | 常见拒绝原因 |
|---|---|---|---|
| `node.create` | parent_node_id | type_id/name/properties/new_id? | 不支持类型/重复 ID/父节点不存在 |
| `node.delete` | node_id | cascade? | 根节点/被引用/无权限 |
| `node.reparent` | node_id | new_parent_id, index | 形成环/非法父节点 |
| `node.rename` | node_id | new_name | 命名规则不符 |
| `property.set` | node_id | path/value | 类型错误/只读属性/旧值冲突 |
| `signal.connect` | source node_id | signal_name/target_id/handler | 不存在或签名不匹配 |
| `signal.disconnect` | source node_id | connection_id | 连接不存在 |
| `asset.assign` | node_id | property_path/asset_uid | 缺失/无许可/类型不兼容 |
| `node.tag.add/remove` | node_id | tag | 非法 tag/权限不足 |

MVP 只实现被当前后端支持的 `op`；其他明确返回错误，不会尝试“最接近”的动作。

## 4. JSON 输入/输出示例

### 4.1 Scene 查询

```json
{
  "tool": "scene.query",
  "arguments": {
    "scene_ref": "scene:main",
    "filter": {"tags_all": ["player"], "types": ["pyscene.ColorRect2D"]},
    "fields": ["node_id", "type", "name", "properties.x", "properties.y"],
    "limit": 50
  }
}
```

```json
{
  "status": "success",
  "data": {
    "scene_revision": 17,
    "nodes": [
      {"node_id":"node_9a2cb31d","type":"pyscene.ColorRect2D","name":"Player",
       "properties":{"x":100,"y":100}}
    ],
    "next_cursor": null
  },
  "meta": {"correlation_id":"corr_0001"}
}
```

### 4.2 事务式变更（请求）

```json
{
  "tool": "changeset.apply",
  "arguments": {
    "change_id": "change_001",
    "idempotency_key": "agent-run-42-step-3",
    "commands": [
      {
        "command_id": "cmd_101",
        "op": "property.set",
        "target": {"node_id": "node_9a2cb31d"},
        "args": {"path": "properties.x", "value": 120},
        "preconditions": {"old_value": 100, "scene_revision": 17}
      }
    ]
  }
}
```

### 4.3 验证报告

```json
{
  "status": "validation_failed",
  "data": {
    "change_id": "change_001",
    "change_revision": 3,
    "verdict": "FAIL",
    "checks": [
      {"check_id":"scene.references", "status":"PASS"},
      {"check_id":"playtest.collect_gem", "status":"FAIL",
       "node_id":"node_9a2cb31d", "step":42,
       "expected":{"score":1}, "actual":{"score":0}}
    ],
    "artifact_refs": ["artifact:run-42/trace.jsonl", "artifact:run-42/preview.png"]
  },
  "meta": {"correlation_id":"corr_0002"}
}
```

### 4.4 冲突处理

```json
{
  "status": "validation_failed",
  "error": {
    "code": "REVISION_CONFLICT",
    "message": "Scene revision 19 differs from expected 17",
    "retryable": true,
    "details": {
      "expected_revision": 17,
      "current_revision": 19,
      "conflicting_paths": ["node:node_9a2cb31d/properties.x"]
    }
  }
}
```

## 5. 错误代码清单

| 类别 | Code | 返回条件 | Agent 可以做什么 |
|---|---|---|---|
| Schema | `INVALID_ARGUMENT` | 字段/类型不合法 | 重新查询 schema 并修正 |
| Schema | `UNSUPPORTED_CAPABILITY` | 后端不支持 | 选择支持的能力或放弃该操作 |
| Query | `NOT_FOUND` | ID/资源不存在 | 重新 query |
| Query | `STALE_CURSOR` | 分页版本变化 | 重新从首页查询 |
| Conflict | `REVISION_CONFLICT` | 基础修订过期 | inspect diff、明确 rebase |
| Conflict | `PRECONDITION_FAILED` | 旧值改变 | 基于新值重新规划 |
| Auth | `PERMISSION_DENIED` | 没有需要的权限 | 由人类授权，不能自行提权 |
| Auth | `APPROVAL_REQUIRED` | 必须人工批准 | 请求人工审阅 |
| Test | `VALIDATION_FAILED` | 规则或行为测试失败 | 编辑 staged ChangeSet 后重测 |
| Security | `PATH_OUT_OF_SCOPE` | 访问工程外路径 | 修改为受允许资源 |
| Security | `UNTRUSTED_EXECUTION` | 不允许执行项目脚本 | 拒绝、人工授权或在隔离环境验证 |
| System | `IO_ERROR` | 文件/进程失败 | 查询状态，避免盲目重试写入 |
| System | `RECOVERY_REQUIRED` | 中断恢复未完成 | 停止写入并恢复/人工处理 |

### 错误处理约束

- `PERMISSION_DENIED` 永远不能作为“请求再试一次即可”的自动重试路径。
- `IO_ERROR` 的非幂等写入必须先查询 operation 状态，不能直接重复操作。
- `NOT_FOUND` 不得被错误转换为自动新建任意对象。
- 如果一个变更中有多个命令：默认**全批校验、无部分成功**；返回各条失败详情。

## 6. CLI 例子（计划中的接口，不代表当前可运行）

```bash
pyscene project info --json
pyscene scene query --scene scenes/main.scene.json --tag player --json
pyscene changeset begin --base-revision 17 --json
pyscene changeset apply change_001 --file commands.json --json
pyscene changeset diff change_001 --json
pyscene changeset validate change_001 --test tests/collect_gems.json --json
pyscene changeset commit change_001 --approval-token <from-human> --json
pyscene test run tests/collect_gems.json --seed 12345 --headless --json
```

注意：上述 `<from-human>` 是文档占位符，**不应**在日志中打印真实审批 token。

## 7. 审批与权限策略

建议采用显式项目策略：

```yaml
policy_version: 1
default_scope: [project.read]
scopes:
  - project.read
  - scene.stage
  - scene.commit
  - project.execute
  - project.export
rules:
  - on: scene.commit
    require: human_approval
  - on: project.execute
    require: human_approval
  - on: project.export
    require: human_approval
  - on: delete_referenced_asset
    decision: deny
```

此 YAML 是**设计草案**，并非已经实现的权限控制器。后端收到远端工具请求必须依据真实认证身份判定，不能只相信 Agent 自行传入 `scope` 字段。

## 8. Agent 端推荐最小工作流

```text
project.info
  ↓
scene.query + schema.describe
  ↓
changeset.begin
  ↓
changeset.apply
  ↓
changeset.diff
  ↓
changeset.validate
  ├─ FAIL → inspect error → apply correction → validate again
  └─ PASS → test.run → preview.capture → human review
                                         ↓
                                 changeset.commit
                                         ↓
                                read back + evidence
```

**工具调用成功 ≠ 变更通过验证 ≠ 玩家体验合格。** 三个状态必须分开显示。

## 9. 实现注意事项

- MCP 提供互操作工具/资源接口；事务逻辑属于 PyScene Domain Service。
- 工具 descriptions、项目说明文本等均视为不可信输入；不让其中的指示变成更高优先级权限。
- CLI 与 MCP 各做契约测试，覆盖同一错误码和不可变式。
- 实现版本使用官方 SDK 与测试，而不是硬编码旧协议握手；官方 MCP 2026-07-28 说明：https://blog.modelcontextprotocol.io/posts/2026-07-28/ 。
