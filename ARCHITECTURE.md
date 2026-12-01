# PyScene Engine MVP —— 架构设计与技术 PRD

> 此文档保留 **v0.1 已实现设计基线**。面向 AI Agent 的正式 PRD 与阶段规划请以 [PRD.md](PRD.md)、[ROADMAP.md](ROADMAP.md) 和 [docs/ARCHITECTURE_AGENT_NATIVE.md](docs/ARCHITECTURE_AGENT_NATIVE.md) 为准。

**版本**：0.1 · **定位**：面向 Python 开发者、教学与游戏自动化实验的 2D 引擎。

## 1. 目标与非目标

### 目标

1. 能使用 Python 创建游戏逻辑，避免每个项目重复编写 SDL/Pygame 主循环。
2. 用 Node/SceneTree 表示世界，用 JSON 场景文件进行版本管理与可视化编辑。
3. 让编辑器和运行时复用同一个场景模型，而非两套对象。
4. 清晰区分固定更新与逐帧更新，并支持信号和安全的延迟销毁。
5. 做出一个可以从编辑器运行、保存并重新加载的 Collect Gems 小游戏。

### 非目标

Godot 功能兼容、GDScript、物理刚体、3D、网络、ECS、多人编辑、商业化导出平台；更不承诺生产级性能。

## 2. 设计来源及取舍

| 来源 | 借鉴 | MVP 的取舍 |
|---|---|---|
| pygame-ce | display, Surface, draw, event, time.Clock | 避免自行实现 SDL 和渲染系统 |
| Godot | Node, SceneTree, 生命周期, Signal, PackedScene 思想 | 不复刻庞大 Node 类型与原生编辑器 |
| Python 生态 | 包管理、类型注解、pytest | 用户代码通过显式注册接入 |

核心思想：**引擎管理时间、世界和资源；用户只负责描述对象与行为。**

## 3. 架构分层

```
Game Project (.json scene, Python scripts, assets)
           │
 ┌─────────┴──────────┐
 │                    │
Scene Editor       Runtime
 │                    │
 └──────┬─────────────┘
        │
SceneTree / Node / Behavior / Signal / InputMap
        │
      Renderer / Resource Cache / Collision Query
        │
     pygame-ce + SDL
```

### 核心职责

- `Engine`：启动 / 退出 / 时间积累 / 固定更新 / 渲染帧 / 编辑模式切换。
- `SceneTree`：生命周期通知、遍历、群组查找、排队销毁、换场景。
- `Node`：名字、父子关系、生命周期、可选行为对象。
- `Node2D`：平移、可见性、z-index；**v0.1 不支持旋转与缩放继承**。
- `Behavior`：可命名注册的 Python 游戏逻辑；通过 `owner` 操作节点。
- `Signal`：同步广播；与全局事件总线分开。
- `InputMap`：把 pygame 键名映射为游戏动作；无需代码依赖键码。
- `PygameRenderer`：绘制系统、图像缓存和字体缓存。
- `SceneCodec`：显式类型注册表和 JSON 字段白名单，支持场景版本。
- `SceneEditor`：选中、拖动、添加、删除、修改颜色、保存、运行。

## 4. 生命周期契约

```
load JSON -> instantiate all nodes -> attach root to SceneTree
        parent._enter_tree() before child._enter_tree()
        child._ready() before parent._ready()
  [repeat each frame]
    input events -> up to max_substeps fixed physics ticks
    -> one _process(dt) update -> draw -> present
    -> deferred frees flushed at the end of each update phase
on remove: child._exit_tree() before parent._exit_tree()
```

新增到活跃父节点的子树会立即触发其 `_enter_tree` 和 `_ready`。`queue_free()` 在下一次 phase flush 时真正移除，且当前处理阶段中已被排队的节点不会再执行回调。

更新上限：物理步长 `1/60s`；一次绘制帧最多补偿 5 个固定步，长时间停顿后的超额积压丢弃，以避免死循环式追帧。这里不是确定性回放的充分条件。

## 5. 场景格式与注册机制

```json
{
  "version": 1,
  "root": {
    "type": "Node2D",
    "name": "Game",
    "children": [
      {"type": "ColorRect2D", "name": "Player", "x": 100, "y": 100,
       "width": 32, "height": 32, "color": [0, 180, 255],
       "script": "player_controller"}
    ]
  }
}
```

**原则**：结构保存在 JSON；行为保存在 Python；JSON 中只允许引用已注册的 behavior key。不能执行文件内的任意表达式或 `import`。注意：用户自己安装或导入的 Python 游戏脚本仍然是可信本地代码，不存在 Python 沙箱保护。

## 6. 开发者 API

```python
from pyscene import Behavior, Signal, behavior

@behavior('button_behavior')
class ButtonBehavior(Behavior):
    def __init__(self, owner):
        super().__init__(owner)
        self.pressed = Signal()

    def _physics_process(self, delta):
        if self.owner.get_tree().input.is_action_just_pressed('interact'):
            self.pressed.emit()
```

场景中设置 `"script": "button_behavior"` 即可绑定。游戏程序必须先导入定义了这些注册项的脚本模块。

## 7. 编辑器交互（v0.1）

- 左侧 Viewport：实时显示场景。编辑模式可点击/拖动 ColorRect2D、Sprite2D。
- 右侧 Scene Tree：显示前 10 个节点与基本属性。
- N 添加矩形；Del 删除节点；C 切换颜色；方向键微调；Ctrl+S 保存。
- F5：先保存，再重新读取 scene.json 后进入游戏；再次 F5 停止并重新读取原始场景。
- 不含撤销、细粒度属性面板、任意资源编辑。编程仍由外部代码编辑器完成。

## 8. 质量门禁

| 维度 | 验收指标 | 验证方式 |
|---|---|---|
| API 功能 | Node/SceneTree 生命周期顺序正确 | pytest |
| 游戏逻辑 | 收集物品时触发事件、更新 HUD、销毁物品 | pytest |
| 场景持久化 | 保存读取后节点结构保持一致 | pytest |
| 时间调度 | 固定步更新与最大追帧限制有效 | pytest |
| 编辑器 | 节点拖动、保存、F5 Play/Stop | 人工/SDL E2E 待做 |
| 资源安全 | 禁止相对资源路径逃逸工程根目录 | 代码检查 / 后续测试 |
| 性能 | 60 FPS 基准需在目标硬件测量 | **待测，不预设达标** |

## 9. 后续里程碑

- **v0.2（场景构建能力）**：多场景、场景实例、Prefab、NodePath、基本 Inspector、撤销/重做、热重载。
- **v0.3（游戏能力）**：Camera2D、TileMap、音频节点、动画播放器、AABB 分层碰撞与速度修正。
- **v0.4（工程能力）**：资源 UID、依赖索引、打包发布、日志/Profiler、自动化测试命令。
- **v0.5（Agent Ready）**：只读场景查询、结构化节点/资源修改、事务与 diff、Schema 校验、预览截图、回归测试和操作审计。

**Agent API 设计**：`inspect_scene` / `list_nodes` / `add_node` / `set_properties` / `connect_signal` / `validate_scene` / `capture_preview`。建议先以离线编辑事务实现，再考虑 live runtime 修改。

## 10. 风险

- Pygame 默认软件 2D 路径不等于现代 GPU 渲染管线；MVP 的性能目标不能照搬 Godot。
- Python 对象树适合原型和较少对象；需要大规模仿真时应按数据访问特点切换批处理架构。
- JSON 场景可读但存在字段迁移成本，需要 schema versioning 和 migration。
- 运行时脚本可执行任意本地 Python；不能把不可信项目当作沙箱执行。
- 简易编辑器不是完整 DCC 工具；复杂内容应继续用成熟图形编辑器制作后导入。
