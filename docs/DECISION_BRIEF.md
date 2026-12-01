# 技术路线决策简报：自研 Pygame、Godot 插件还是双路线？

> 日期：2026-12-01。外部产品能力来自当日检索的官方文档与社区仓库公开说明，社区功能应以锁定版本实际测试为准。

## 1. 三种方案对比

| 维度 | A：纯 Pygame 自研引擎 | B：纯 Godot Agent 插件 | C：PyScene Core + Godot Adapter |
|---|---|---|---|
| 首次落地速度 | 中，现有 MVP 基础可用 | 快，可复用大量成熟能力 | 中，先做好共享领域核心 |
| 引擎底层可控性 | 高 | 中（受 Godot 框架限制） | 高（Native）/ 中（Godot） |
| 物理/动画/渲染成熟度 | 低，需要逐步开发 | 高，复用 Godot | 分层依赖，各自不同 |
| Agent-native 事务创新 | 可完整掌控 | 需要桥接现有 Undo/资源语义 | 可在 Domain 实现并适配 |
| 大规模游戏生产能力 | 近期有限 | 较强 | Godot 端可获得能力 |
| 开发维护复杂度 | 中到高 | 较低（若目标只做工具桥） | 高（两后端），必须限制子集 |
| 教学/研究价值 | 高 | 中 | 高 |
| 与现有 Godot MCP 竞争 | 不完全同赛道 | 高度重叠 | 差异化在事务/验证/证据 |

**决策**：选 C，但采用 **A→C 渐进交付**，而不是一开始开发两个完整运行时。若 G4 对照实验显示自身核心价值不成立，应转向 B 或聚焦验证平台。

## 2. 已验证的外部能力（资料级核验，非项目集成验证）

- `pygame-ce` 通过 Surface、display、events 提供基础 2D 软件帧缓冲和窗口能力： https://pyga.me/docs/ref/display.html
- Godot `EditorPlugin` / `EditorInspectorPlugin` 可扩展编辑器、属性面板： https://docs.godotengine.org/en/stable/classes/class_editorplugin.html 和 https://docs.godotengine.org/en/stable/classes/class_editorinspectorplugin.html
- Godot Resource/PackedScene 支持资源加载与场景实例化： https://docs.godotengine.org/en/stable/tutorials/scripting/resources.html
- Godot CLI 提供 headless 模式用于没有显示设备的执行： https://docs.godotengine.org/en/stable/tutorials/editor/command_line_tutorial.html
- MCP 在 2026-07-28 发布新的规范核心与 SDK： https://blog.modelcontextprotocol.io/posts/2026-07-28/
- Godot 社区 MCP 先例（**项目自述，仅作竞品候选**）： https://github.com/Sods2/godot-mcp 、https://github.com/hybridindie/godot-mcp 、https://github.com/satelliteoflove/godot-mcp

## 3. 必须验证的假设

| ID | 假设 | 阶段 | 判定实验 |
|---|---|---|---|
| H1 | 结构化命令可减少错误修改 | G4 | 对照同模型直接编辑文件 |
| H2 | Headless replay 比只看截图更可靠 | G3/G4 | 对诱发逻辑回归的样例比较检测率 |
| H3 | SceneIR 能同时支持 Python 与 Godot 有意义的 2D 子集 | G6 | 固定合同操作双路通过 |
| H4 | 复杂项目不会因全量 Agent 上下文而失效 | G4/G7 | 1000 节点分页/context budget 验证 |
| H5 | 人类愿意审阅批次 diff 而不是逐条工具调用 | G8 | ≥5 位用户实际操作观察 |

## 4. 不建议现在投资的事项

- 自研 GPU 渲染管线、全新物理刚体求解器。
- 通用跨 3D 引擎场景格式和所有材质转换。
- 在游戏帧循环中同步调用 LLM。
- 没有可靠事务/验证系统前，扩充数百个工具。
- 还没有任务金标时，用主观演示评价 Agent “智能程度”。

## 5. 最小投资回报检验点

**第 13 周 Alpha 检验**：一个外部 Agent 可在 Collect Gems 项目完成创建、检查、验证、审阅、提交、回滚。必须提供对照数据，而不仅是视频演示。

**第 20 周 Godot 检验**：完整支持至少一个 Godot 4 的有限 2D 读写+验证闭环；如果实现成本过高，留在 Python 验证平台而不是强行扩张。

**第 24 周 Beta 检验**：开放可重跑的 60 项任务评测和至少 3 个完整示例、发表可审计报告及当前限制。
