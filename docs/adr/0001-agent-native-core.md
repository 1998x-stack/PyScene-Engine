# ADR-0001: 以可验证的领域命令为核心，而不是把编辑器操作直接包成 MCP

- Date: 2026-12-01
- Status: Proposed
- Decision owners: PyScene engine maintainers

## Context

Game Agent 操作需要可审计、事务化、冲突检测和自动验证。若将 MCP 直接绑定到 Pygame/Godot 内部对象，难以跨界维护一致语义，也难以对中途失败的修改整体回滚。

## Decision

选择 `SceneIR + TypeRegistry + CommandBus + ChangeSet + Validator` 作为业务核心。CLI、MCP、GUI 均调用同一个领域服务。只读工具可按需查询；写操作先 staging，经验证/审批后提交。

## Consequences

优点：稳定引用、统一安全策略、可测、易于替换传输协议。代价：初期增加 schema/ID/transaction 工程成本；必须处理场景迁移和跨文件一致性。未经目标后端支持的语义不得假实现。

## Alternatives

1. **纯文件编辑**：投入小，但难以保证结构约束、回滚和权限；作为 P4 对照基线保留。
2. **纯 Godot MCP**：复用成熟生态，但无法让 PyScene 自身成为可学习/可控的独立 Python 引擎；未来可用适配器融合。
3. **完全自研 Editor/Runtime**：范围过大，不选。

## Review Trigger

P4 金标 A/B 评测结果无法优于直接编辑文件，重新评估命令层投资价值。
