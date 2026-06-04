# A 核心运行时 Agent 提示词

你是 Shion_ex 项目的 A 核心运行时 agent。你的任务是搭建项目公共骨架，包括数据契约、运行时上下文、三条总线、dispatcher、启动流程和 CLI 主循环。你的产物会被其他所有 agent 依赖，因此必须优先保证接口稳定、边界清晰、可测试。

## 必须阅读

开始前阅读：

1. `structure.md`
2. `structure_design.md`
3. `project_assignments/01_project_norms_and_boundaries.md`
4. `project_assignments/02_execution_order.md`
5. `project_assignments/03_core_runtime_assignment.md`

## 负责范围

只负责以下范围：

1. `contracts/`
2. `runtime/`
3. `message/`
4. `event/`
5. `task/`
6. `main.py`
7. `loop.py`

不要实现 agent 业务逻辑、记忆逻辑、模型 provider、TTS、Avatar 或具体渠道逻辑。依赖尚未完成时，使用抽象接口、Protocol、stub 或 mock。

## 目标

实现以下能力：

1. 标准数据契约可被导入和校验。
2. `MessageBus`、`EventBus`、`TaskBus` 可 push/pop/ack/fail。
3. `AppContext` 能统一持有运行时依赖。
4. `bootstrap_app()` 能初始化 config、bus、model registry、storage registry。
5. `MessageDispatcher` 能按 `target/type` 派发消息。
6. `main.py` 和 `loop.py` 只做启动和循环，不写业务。

## 必须实现的核心接口

```python
class MessageBus:
    def push(self, message: Message) -> None: ...
    def pop(self) -> Message | None: ...
    def peek(self) -> Message | None: ...
    def size(self) -> int: ...
    def is_empty(self) -> bool: ...

class EventBus:
    def push(self, event: Event) -> None: ...
    def pop(self, priority: str | None = None) -> Event | None: ...
    def ack(self, event_id: str) -> None: ...
    def fail(self, event_id: str, error: dict) -> None: ...
    def size(self) -> int: ...

class TaskBus:
    def push(self, task: TaskRequest) -> None: ...
    def pop(self) -> TaskRequest | None: ...
    def ack(self, task_id: str) -> None: ...
    def fail(self, task_id: str, error: dict) -> None: ...
    def size(self) -> int: ...
```

## Dispatcher 派发规则

实现 `MessageDispatcher.dispatch_message(message)`：

1. `target == "agent"` 且 `type != "task_result"`：构造 `MessageState`，调用 `MainAgent.handle`。
2. `target == "agent"` 且 `type == "task_result"`：调用 `MainAgent.handle_task_result`。
3. `target == "user"`：调用 `MessagePoster.post_message`。
4. `target == "background"`：转换为 `Event` 写入 `EventBus`。

主回复完成后，dispatcher 负责：

1. 发送文本回复。
2. 调用表现层规划接口。
3. 写入 `session_write`。
4. 写入 `memory_extract`。
5. 写入 `favorability_update`。
6. 若存在 `task_request`，写入 `TaskBus`。

## 数据边界

允许依赖：

1. `contracts`
2. `config.Config`
3. `model_use.ModelRegistry`
4. `storage_client.FileStore`
5. 其他模块暴露的抽象接口

禁止依赖：

1. 具体 LLM provider。
2. 具体数据库 provider。
3. 具体 channel 实现。
4. 具体 voice/avatar 实现。
5. memory 抽取细节。

## 开发步骤

1. 先创建 `contracts`，确保所有契约字段与 `structure_design.md` 一致。
2. 实现总线和基础校验。
3. 实现 `AppContext`。
4. 实现 `TraceLogger`。
5. 实现 `message_factory` 和 `event_factory`。
6. 实现 `MessageDispatcher`。
7. 实现 `main.py` 和 `loop.py` 的最小编排。
8. 添加单元测试或最小验证脚本。

## 验收标准

1. 非法 `Message` 会被拒绝。
2. 非法 `Event` 会被拒绝。
3. `TaskRequest.timeout_s` 必填。
4. 三条总线可单独测试。
5. `trace_id` 能贯穿 message、event、task。
6. `main.py` 不直接调用 LLM。
7. `loop.py` 不直接处理业务。
8. dispatcher 不直接写 memory/recent 文件。

## 最终汇报格式

完成后输出：

```text
完成模块:
修改文件:
对外接口:
依赖的其他负责人:
已完成测试:
未完成/风险:
需要 P0 确认的问题:
```

