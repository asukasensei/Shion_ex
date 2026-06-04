# A 核心运行时负责人任务书

负责范围：

1. `contracts/`
2. `runtime/`
3. `message/`
4. `event/`
5. `task/`
6. `main.py`
7. `loop.py`

目标：搭建所有模块共同依赖的契约、总线和运行骨架，让其他负责人可以围绕标准接口并行开发。

## 1. 必须完成的文件

| 文件 | 职责 |
| --- | --- |
| `contracts/message.py` | 定义 `Message`、`MessageContent`、`MediaItem` |
| `contracts/event.py` | 定义 `Event` 和事件状态 |
| `contracts/task.py` | 定义 `TaskRequest`、`TaskResult` |
| `contracts/state.py` | 定义 `MessageState` |
| `contracts/response.py` | 定义 `AgentResponse` |
| `contracts/presentation.py` | 定义 `PresentationPlan` |
| `contracts/memory.py` | 定义 `MemoryRecord` |
| `contracts/errors.py` | 定义统一异常 |
| `runtime/app_context.py` | 保存运行时依赖 |
| `runtime/bootstrap.py` | 初始化 config、bus、model、storage |
| `runtime/dispatcher.py` | 消费 MessageBus 并派发 |
| `runtime/lifecycle.py` | 启停后台 worker 和 avatar server |
| `runtime/trace.py` | trace 和耗时记录 |
| `message/message_bus.py` | 实时消息队列 |
| `message/message_factory.py` | 外部输入转 Message |
| `message/message_post.py` | 回复发送到渠道或 CLI |
| `event/event_bus.py` | 后台事件队列 |
| `event/event_factory.py` | 业务数据转 Event |
| `task/task_bus.py` | 长任务队列 |
| `main.py` | 程序启动入口 |
| `loop.py` | 主循环 |

## 2. 数据边界

### 可以依赖

1. `contracts`
2. `config.Config`
3. `model_use.ModelRegistry`
4. `storage_client.FileStore`
5. 其他模块暴露的抽象接口

### 不可以依赖

1. 具体 LLM provider。
2. 具体数据库 provider。
3. 具体 channel 实现。
4. 具体 voice/avatar 内部实现。
5. memory 抽取细节。

## 3. 输出接口

### `MessageBus`

```python
class MessageBus:
    def push(self, message: Message) -> None
    def pop(self) -> Message | None
    def peek(self) -> Message | None
    def size(self) -> int
    def is_empty(self) -> bool
```

输出给：

1. `MessageDispatcher`
2. 测试模块

### `EventBus`

```python
class EventBus:
    def push(self, event: Event) -> None
    def pop(self, priority: str | None = None) -> Event | None
    def ack(self, event_id: str) -> None
    def fail(self, event_id: str, error: dict) -> None
    def size(self) -> int
```

输出给：

1. `BackgroundWorker`
2. 测试模块

### `TaskBus`

```python
class TaskBus:
    def push(self, task: TaskRequest) -> None
    def pop(self) -> TaskRequest | None
    def ack(self, task_id: str) -> None
    def fail(self, task_id: str, error: dict) -> None
    def size(self) -> int
```

输出给：

1. `SubAgent`
2. 测试模块

## 4. Dispatcher 规则

`MessageDispatcher.dispatch_message(message)` 必须按以下规则处理：

| 条件 | 动作 |
| --- | --- |
| `message.target == "agent"` 且 `message.type != "task_result"` | `StateBuilder.build` -> `MainAgent.handle` |
| `message.target == "agent"` 且 `message.type == "task_result"` | `MainAgent.handle_task_result` |
| `message.target == "user"` | `MessagePoster.post_message` |
| `message.target == "background"` | 转为 `Event` 写入 EventBus |

主回复完成后，由 dispatcher 统一负责：

1. 调用 `MessagePoster`。
2. 调用 `BehaviourPlanner`。
3. 写入 `session_write`。
4. 写入 `memory_extract`。
5. 写入 `favorability_update`。
6. 若存在 `task_request`，写入 `TaskBus`。

## 5. 与其他人员的接口

| 对接对象 | 交付给对方 | 从对方获得 |
| --- | --- | --- |
| B Agent 负责人 | `MessageState`、`TaskBus`、`EventBus` | `MainAgent.handle`、`AgentResponse` |
| C 记忆后台负责人 | `EventBus`、`Event` | `BackgroundWorker`、`MemoryApi`、`RecentStorageApi` |
| D 输入表现负责人 | `MessageBus`、`MessagePoster` 接口 | `ChannelAdapter`、`BehaviourPlanner` |
| E 模型工具负责人 | `AppContext`、`ModelRegistry` 期望接口 | `Config`、`ModelRegistry`、`ToolRegistry` |
| F 测试负责人 | 契约测试入口 | 测试反馈 |

## 6. 验收清单

1. `Message` 非法字段会被拒绝。
2. `Event` 非法状态会被拒绝。
3. `TaskRequest.timeout_s` 必填。
4. 三条总线可单独测试。
5. `trace_id` 能贯穿 message、event、task。
6. `main.py` 只做启动编排。
7. `loop.py` 不直接调用 LLM。
8. dispatcher 没有直接写 memory/recent 文件。

## 7. 交付顺序

1. `contracts`
2. `message_bus`、`event_bus`、`task_bus`
3. `AppContext`
4. `TraceLogger`
5. `message_factory`
6. `dispatcher`
7. `main.py`、`loop.py`
8. `message_post` CLI mock

