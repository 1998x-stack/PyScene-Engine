# ADR-0002: Pygame 原生后端优先，Godot 作为后期受限能力适配器

- Date: 2026-12-01
- Status: Proposed

## Context

PyScene v0.1 已实现 Pygame 2D Runtime/Node/Scene。Godot 拥有成熟编辑器、渲染、物理、动画和 headless CLI，并存在多个现成 MCP 桥接项目。

## Decision

P0-P5 在 PyScene Native 上完成 SceneIR/CommandBus/Replay/Agent Loop，避免一开始同时维护两个底层世界。P6 仅对受支持的 Godot 4 2D 功能暴露 Backend Port。用户不需要将 Godot 资源全量转换为 PyScene JSON。

## Why

- 原生后端适合研究和验证协议；Godot 适配器用于扩大真实游戏生产能力。
- 共享的是领域意图、权限、审计和测试结果，不要求材质/动画/物理完全一致。
- `UNSUPPORTED_CAPABILITY` 优于静默转换错误。

## Alternatives

- **只做 Godot 插件**：商业实用性强、研发投入低；但缺少独立最小运行时研究平台。若 Beta 使用数据明显倾向 Godot，可以转为主路线。
- **同步支持两个后端完整功能**：工期风险过高，不选。

## Review Trigger

G6 的支持成本显著超标或 2D 映射复杂度持续上升，则收缩到 Godot 只读检查 + 原生脚本验证，暂停编辑写入。
