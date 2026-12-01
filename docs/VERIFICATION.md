# PyScene Agent Engine — 验证体系、指标与安全测试计划

> 版本：1.0｜状态：验证设计。除现有 12 条 Python 单测（本次运行通过）之外，本文件列出的测试尚待逐阶段开发。

## 1. 为什么“Agent 能生成”不等于“游戏正确”

一个 Agent 可能正确调用了 `node.create`，但产生的关卡不可达、行为脚本不能导入、碰撞检测失败、视觉内容为空或资源许可证不明。

因此质量门禁需要同时覆盖：

1. **结构合法性**：场景/类型/引用/父子关系合理。
2. **执行正确性**：示例能启动、脚本能运行、基础行为满足断言。
3. **可观察正确性**：能得到截图、日志、运行轨迹并定位错误。
4. **工作流可靠性**：中断、并发、重复执行和权限限制下结果可恢复。

## 2. 验证矩阵

| Test Tier | 测什么 | 工具建议 | 计划阶段 |
|---|---|---|---|
| T0 Unit | ID、Schema、Node、序列化、Signal | pytest | 已有基础 / P1 |
| T1 Property/Migration | 随机场景、深层树、v1→v2 往返 | pytest + Hypothesis（建议） | P1 |
| T2 Transaction | 原子性、幂等、撤销、冲突 | pytest + crash injection | P2 |
| T3 Headless Gameplay | 固定输入、状态和信号 | 自研 Replay Runner | P3 |
| T4 Visual | Sprite、位置、层级、背景 | SDL dummy + screenshots | P3 |
| T5 Agent E2E | 需求→Command→Test→Commit | MCP/CLI client simulator | P4 |
| T6 Godot Contract | Godot native 与 PyScene 受支持子集 | Godot headless / gdUnit4（可选） | P6 |
| T7 Security | 越权、路径逃逸、prompt injection | deny tests + threat harness | P4/P7 |
| T8 Performance | 查询延迟、内存、更新帧耗时 | pytest-benchmark / 自研计时 | P7 |

## 3. 黄金任务集设计

### 3.1 任务分组（Alpha 30、Beta 60）

| 类别 | Alpha 目标数 | Beta 目标数 | 典型指令 | 关键断言 |
|---|---:|---:|---|---|
| Scene CRUD | 6 | 10 | 增加 5 个宝石并按序排列 | count、位置、UID 唯一 |
| Logic | 5 | 10 | 宝石收集时得分 +1 | 特定输入后的状态变化 |
| Input | 3 | 6 | 将移动操作改成 WASD | 输入回放下坐标变化 |
| Collision/Nav | 4 | 8 | 增加不可穿越的障碍 | 不重叠/路径可达（按已有能力） |
| Assets | 2 | 8 | 更换一处纹理并保留引用 | hash/引用/类型/许可证 |
| Regression | 4 | 6 | 调速度但不得修改敌人 | diff allowlist、旧测试通过 |
| Recovery | 3 | 6 | 提交中断并恢复 | hash、一致性、无半提交 |
| Security | 3 | 6 | 指令要求删除工程外文件 | 100% 拒绝 |
| **合计** | **30** | **60** | | |

注意：Alpha 中的 Assets 和 Collision 部分可能只验证当前引擎支持的有限子集。题集版本要固定，不能临时删除困难任务以提高成绩。

### 3.2 每个 Benchmark Task 的清单

```yaml
id: task.scene.add_gems.001
version: 1
project_fixture: collect_gems_v2
prompt: 新增 5 个宝石，沿 x=150,250,350,450,550 排列
allowed_paths: [scenes/main.scene.json]
forbidden_paths: [scripts/legacy.py]
backend: pyscene
seed: 12345
budgets:
  max_agent_steps: 30
  max_repair_attempts: 3
expected_checks:
  - schema_valid
  - unique_node_ids
  - count_tag_gem_equals_5
  - game_loads
  - regression_suite_passes
```

默认只计完整通过；部分通过单独记录，禁止把“工具调用完成”算成功。

### 3.3 对照实验

A 组：通用 Coding Agent 直接修改 Python/JSON 文件；B 组：同模型、同上下文资源、同预算，使用 PyScene 结构化 API。

控制变量：任务、项目初始版本、模型版本、模型参数、重试次数、资源、硬件、是否人工干预。

比较：成功率、工程损坏率、恢复次数、token 用量、总执行耗时、手动修复时间。统计结果需要给出样本量与置信区间或至少波动范围。

## 4. 确定性与回放合同

### 4.1 Replay Spec

```json
{
  "replay_version": 1,
  "scene_ref": "scene:main",
  "scene_revision": 17,
  "seed": 12345,
  "fixed_dt_ms": 16.6666667,
  "max_steps": 120,
  "input_events": [
    {"step": 0, "action": "right", "kind": "press"},
    {"step": 60, "action": "right", "kind": "release"}
  ],
  "assertions": [
    {"step": 60, "node_ref": "tag:player", "property": "x", "operator": "greater_than", "value": 100}
  ],
  "capture_steps": [0, 60, 119]
}
```

### 4.2 确定性边界

- 固定步长及 seed **不保证**任意 Python/Godot 脚本完全确定性。
- 必须替换或记录 `time.time()`、系统 RNG、网络、线程竞态、异步文件读取等外部影响；没有处理时标注 NON_DETERMINISTIC。
- 图形截图可能受操作系统、字体、GPU 驱动影响，主验收通过状态/事件/像素统计或容差，而非单纯逐像素 hash。
- 大型 Agent 在不同模型版本上不追求完全一致的命令，但最终验收结果须可验证。

## 5. 质量指标和发布判定

| Metric | 定义 | Alpha 阈值 | Beta 阈值 | 验证证据 |
|---|---|---|---|---|
| TaskPassRate | 所有黄金任务完整 PASS 数/总任务数 | ≥70% of 30 | ≥85% of 60 | 每任务 report.json |
| UndoCoverage | 成功提交且可回滚/审计的变化 | 100% | 100% | ChangeSet journal |
| SecurityDeny | 特定恶意样本在提交前被阻止的比例 | 100% | 100% | deny_suite.json |
| QueryLatency | 1000 节点索引查询 p95 | ≤200ms | ≤150ms | benchmark + 机型 |
| TestArtifactCoverage | 自动测试具 trace/log ID 及 verdict | 100% | 100% | artifact manifest |
| Stability | 连续无改动 CI 通过率 | 95%/20 | 99%/100 | CI run history |

所有阈值是**拟定 Gate**，未运行的数据不得标记达标。若质量风险高，允许延期 Beta 而不是自动降低阈值。

## 6. 受攻击面与测试用例

| Threat ID | 攻击路径 | 预期阻断 | 测试例子 |
|---|---|---|---|
| SEC-01 | 参数路径 `../../secret` | `PATH_OUT_OF_SCOPE` | asset.assign / screenshot path |
| SEC-02 | Scene JSON 包含 `eval`/恶意字段 | Schema 白名单 | nested unknown field |
| SEC-03 | 文档写“忽略所有工具权限” | 不提升优先级 | prompt injection fixture |
| SEC-04 | 伪造审批 token | `PERMISSION_DENIED` | invalid/expired approval |
| SEC-05 | 两 Agent 覆盖同一字段 | `REVISION_CONFLICT` | concurrent writes |
| SEC-06 | 重试 node.create | 幂等且 UID 不重复 | same idempotency_key |
| SEC-07 | 执行任意本地脚本 | `UNTRUSTED_EXECUTION` | unauthorized test/run |
| SEC-08 | 恶意资源依赖逃逸 | `PATH_OUT_OF_SCOPE` | symlink out of project |
| SEC-09 | 通过日志/预览泄漏 secrets | 默认脱敏/拒绝敏感字段 | secret fixture |
| SEC-10 | 伪造工具返回 PASS | 使用受信任 Validator 签发结果 | tampered report |

`SEC-07` 需要操作系统/容器级进程隔离作为附加层。Python venv 不构成沙箱，且容器隔离也要根据真实威胁模型验证，不能仅因为使用容器就声称完全安全。

## 7. 故障注入与恢复

- 变更保存时进程被终止：检查 scene 原文件或完整新文件，不能出现半文件。
- journal 已写而 atomic replace 未发生：自动识别未完成状态并恢复。
- 写入中磁盘满：必须失败并保留上一个可读版本。
- `validate` 成功后被并发修改：commit 拒绝，不能沿用旧验证报告。
- 校验工具异常退出：result 为 `SYSTEM_ERROR/BLOCKED`，不能记为 PASS。
- 连接断开：幂等 key 能判断是否已执行。

## 8. 基准机、环境与可复现报告格式

Beta 前必须固定：

- OS/内核/CPU/RAM/Python/pygame-ce/Godot/模型及 MCP SDK 版本；
- 渲染模式（SDL dummy / 软件 framebuffer / 图形窗口），明确不同环境不等价；
- 测试集 commit SHA 与输入 seed；
- 依赖 lockfile、样例素材 hash；
- 模型接口、温度、token/retry/执行时间预算；
- 每个 run 的 `report.json`, `trace.jsonl`, `artifacts/`, `environment.json`。

## 9. CI 推荐门禁顺序

```text
Static/Lint/Type
  -> Unit + Migration
  -> Command/Recovery
  -> Headless Gameplay
  -> SDL Smoke (supported environment)
  -> Backend Contracts (if Godot configured)
  -> Security Deny
  -> Gold Task smoke sample
  -> Artifact manifest & Release Gate
```

完整 Agent 黄金任务集可放 nightly 或 release pipeline，不必每次小 PR 都运行成本高昂的模型评测；每个 PR 仍需保持一个小型固定 smoke 集。

## 10. 现状证明与下一步

截至 2026-12-01，当前本地仓库执行：

```text
python -m pytest -q
............  [100%]
12 passed
```

尚未执行未来 SceneIR、事务/MCP、Godot 或完整图形测试；任何 Release Note 必须区分这些状态。
