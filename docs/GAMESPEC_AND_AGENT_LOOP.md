# GameSpec / Agent Loop — 面向 AI 的游戏设计语言与可靠执行流程

> 状态：研究/设计建议。GameSpec 是 PyScene 规划的**声明式需求与验证规格**，不是新的游戏脚本语言，也不是已经实现的组件。

## 1. 为什么只提供节点 API 还不够

Agent 的原始需求通常是：“增加敌人、让战斗更爽、确保难度循序渐进。”

- 场景和节点 API 能表达“有什么对象、哪些属性”，却不能直接表达“为什么这样设计、什么叫成功”。
- 运行时轨迹能证明发生了什么，但必须有判定标准才能知道是否满足玩法目标。
- 因此引入**GameSpec**：把目标、约束、允许修改范围和测试判据持久化，供 Planner/Verifier 共用。

工程分层：

```mermaid
flowchart LR
  NL[自然语言产品需求] --> DS[GameSpec 需求与验收]
  DS --> PLAN[Agent Plan]
  PLAN --> CMD[Typed Scene Commands]
  CMD --> IR[SceneIR + Asset Graph]
  IR --> RUN[Runtime / Replay]
  RUN --> ORA[Verifier Oracle]
  DS --> ORA
  ORA --> DIFF[Pass/Fail + Evidence + Diff]
  DIFF --> PLAN
```

**GameSpec = Intent + Invariants + Test Oracle + Modification Scope**。

## 2. GameSpec 数据草案

```yaml
spec_version: 1
id: spec.patrol_enemy.001
title: 新增可巡逻敌人
project_ref: project:collect_gems
scene_ref: scene:main
objective:
  type: gameplay_feature
  description: 在右侧区域创建一个敌人，按两端巡逻并在接触玩家时扣血
scope:
  allow:
    - scenes/main.scene.json
    - scripts/enemy.py
  deny:
    - scripts/player.py
    - assets/music/**
constraints:
  - id: preserve_player_control
    kind: regression
    test_id: test.player_move
  - id: enemy_inside_bounds
    kind: spatial
    expression: enemy.x >= 400 and enemy.x <= 700
  - id: avoid_unlicensed_assets
    kind: asset_policy
acceptance:
  - id: patrols_both_directions
    kind: replay_assertion
    test_id: test.enemy_patrol
  - id: damages_on_contact
    kind: replay_assertion
    test_id: test.contact_damage
  - id: scene_loads
    kind: runtime_check
approval:
  require_for:
    - script.create
    - scene.commit
```

注意：上述 `expression` 在正式实现中应是**受限声明式表达式 AST/DSL**，绝不能把不可信表达式直接传给 Python `eval()`；示例只说明设计意图。

## 3. 三类条件与验证方式

| 类型 | 例子 | 验证策略 | 是否可自动确定 |
|---|---|---|---|
| Hard invariants | 无环、资源存在、类型正确、没有修改禁止文件 | Schema / static checks | 是 |
| Behavioral assertions | 从起点移动到终点、命中扣血、计分增加 | Replay / state assertions | 规定测试条件后通常可以 |
| Subjective criteria | 更有趣、更有冲击力、更自然 | 截图 + 人评 / 可解释代理评分 | 不能仅依靠单个模型自判 |

Agent 不得把主观要求自动标成 PASS；最多显示 `NEEDS_HUMAN_REVIEW`。

## 4. 一次可靠 Agent 迭代的状态机

```text
INTAKE
  -> CONTEXT_DISCOVERY
  -> PLAN
  -> STAGE
  -> STATIC_VALIDATE
  -> REPLAY_TEST
  -> VISUAL_REVIEW
  -> HUMAN_APPROVAL (when required)
  -> COMMIT
  -> POST_COMMIT_READBACK
  -> DONE
```

失败分支：
- `STATIC_VALIDATE` 失败：修复 Schema、依赖、属性，不必启动引擎。
- `REPLAY_TEST` 失败：收集 trace，定位命令和节点后限次修复。
- `VISUAL_REVIEW` 无法自动判断：标注人工审查，不能自行宣布通过。
- `POST_COMMIT_READBACK` 不匹配：执行恢复或标记故障，不能伪成功。

修复预算由用户或任务定义（如最多 3 次）。超过预算返回仍然可审阅的失败报告和未提交 ChangeSet。

## 5. 结构化游戏知识库的设计

### 5.1 三类知识与检索技术

1. **权威引擎 Schema**：NodeType、字段、API 参数、生命周期、工具限制。通过运行时 Registry 查询，不从普通 RAG 推断。
2. **项目实例图谱**：节点和资产 UID、父子关系、引用、脚本、事件连接、Prefab 继承。可在 SQLite 中保存结构化索引，按类型和图遍历查询。
3. **设计知识与规范文档**：战斗策划、命名规范、美术风格、性能预算、关卡范式。采用关键词+向量混合检索，返回文档版本/段落路径/来源。

### 5.2 权威性层级

```
实时后端能力/类型约束
   > 项目实际状态 + 资产图谱
   > 已批准的 GameSpec / 项目规则
   > 项目文档检索结果
   > 互联网/大模型一般知识
```

如果文档写“玩家速度 150”，但当前场景 Schema/实例值是 180，Agent 必须显示冲突并以实际工程为事实，不得静默用 RAG 覆盖实际值。

### 5.3 Token 预算控制

- 项目概览 ≤2KB（可调）；
- 初次获取树结构只返回深度 2 和类型计数；
- 精确修改时按 ID 获取完整属性；
- RAG 最多返回相关 5 段并附 file/line/version；
- 后续 diff 只传变更字段和局部上下文；
- 所有预算为设计初值，需在 P4 token/correctness A/B 中调整。

## 6. Agent 分工（不是首期多 Agent 实现承诺）

推荐将角色分工定义为接口和产物，而不是运行时强制多个模型：

| 角色 | 输入 | 输出 | 失败责任 |
|---|---|---|---|
| Planner | GameSpec + project summary | 任务计划、影响范围、接受标准 | 缺少约束或范围错误 |
| Researcher | 引擎 Schema、项目资产/文档 | 带定位的上下文包 | 引用失效或知识不一致 |
| Builder | 计划 + typed tool schemas | ChangeSet | 非法命令 / 超权限 |
| Verifier | ChangeSet + TestSpec | 独立 PASS/FAIL 和证据 | 无法复现 / 漏测 |
| Reviewer | Diff + Evidence | 批准/驳回理由 | 不受权限的人无法批准 |

**MVP 用同一个 Agent Host 顺序调度这些阶段即可**；未来若引入多 Agent，仍以持久的 ChangeSet 和审计日志为交接边界，而非相互传递大段自由文本。

## 7. Playtest Agent 的抽象

Playtest Agent 只产生控制意图和观察请求，不直接在游戏主线程运行 LLM：

```text
Observation(StateSnapshot)
  -> Policy Agent (async)
  -> InputAction(action, duration_steps)
  -> Replay Runner (fixed timestep)
  -> Observation + assertions
```

- `StateSnapshot` 包含允许读取的部分游戏状态，不默认泄露私密脚本或所有对象。
- `InputAction` 是离散操作（left/right/jump/interact），带最大步数、权限和超时。
- 工具层禁止同步推理阻塞实时渲染主循环；测试场景以无头模拟优先。
- “可玩性”需要探索覆盖率、目标完成率、死锁检测、路径统计和人类观察联合评估。

## 8. 最小纵向样例：Collect Gems

**需求**：为 Collect Gems 增加 3 个宝石，并确保玩家向右移动后全部拾取。

1. `project.info` 返回 revision、可用能力。
2. `scene.query(tags=gem)` 找到现有宝石节点和坐标。
3. `GameSpec` 规定 3 个新 gem、不得改脚本、需要计分检查。
4. `changeset.begin` 开启 staging。
5. `changeset.apply` 以 3 条 `node.create` 命令加入宝石。
6. `changeset.diff` 显示三个新增节点及坐标，无其他改动。
7. `changeset.validate` 检查 3 个 UID 不冲突且不越界。
8. `test.run` 输入 right 120 步，断言宝石消失、HUD 分数增加。
9. `preview.capture` 输出截图，必要时人类评审视觉排布。
10. 授权后 `changeset.commit`；再读回 SceneRevision 与受影响节点。

**第一条真正值得开发的端到端验收用例**，正是这条闭环；它比同时实现十种游戏类型更有价值。
