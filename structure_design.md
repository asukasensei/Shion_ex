# Shion_ex 总体框架设计

本文档是基于 `structure.md` 和前序总体设计整理出的开发规格，用于规范项目边界、文件职责、调用链路、数据端口和数据契约。后续开发应优先遵循本文档；当实现与本文档冲突时，应先更新设计文档，再修改代码。

## 1. 设计目标

Shion_ex 的目标是构建一个长期陪伴型数字伴侣。系统需要同时满足三类能力：

1. 低延迟对话：用户输入后尽快得到自然回复，并能驱动语音和 Avatar 表达（Live2D 或 PNG 表情）。
2. 长期记忆：系统能持续积累、压缩、整理和调用用户相关记忆。
3. 自主行为：系统能通过 heartbeat、日记、总结、好感度和上下文事件主动发起互动。

架构上必须保证：主对话链路足够短，后台任务可异步执行，所有跨模块数据都通过统一契约传递。

## 2. 总体原则

### 2.1 三条总线

项目统一使用三类总线隔离不同类型的数据流：

| 总线 | 职责 | 典型生产者 | 典型消费者 |
| --- | --- | --- | --- |
| `MessageBus` | 实时交互消息队列 | input、channel、voice_input、heartbeat、subagent | runtime dispatcher、mainagent |
| `EventBus` | 后台事件队列 | mainagent、subagent、background_worker、favorability | background_worker |
| `TaskBus` | 长任务队列，可先由 EventBus 实现 | mainagent、heartbeat | subagent、tool runner |

约束：

1. 主对话链路只直接消费 `MessageBus`。
2. 持久化、记忆整理、日记、总结、好感度更新走 `EventBus`。
3. 工具任务和长耗时任务走 `TaskBus`，任务结果再写回 `MessageBus`。

### 2.2 主链路和后台链路分离

主链路：

```text
输入 -> MessageBus -> StateBuilder -> PromptComposer -> MainAgent -> 输出渠道/表现层
```

后台链路：

```text
EventBus -> BackgroundWorker -> Memory/Recent/Diary/Summary/Favorability
```

主链路不得等待以下任务完成：

1. 记忆抽取。
2. 最近会话压缩。
3. 日记生成。
4. 日总结。
5. 长期记忆整理。
6. 数据库清理。
7. heartbeat 反馈分析。

### 2.3 统一数据契约

所有模块之间传递的数据必须使用以下契约之一：

1. `Message`：实时消息。
2. `Event`：后台事件。
3. `TaskRequest` / `TaskResult`：长任务。
4. `MessageState`：对话上下文快照。
5. `AgentResponse`：主 agent 输出。
6. `PresentationPlan`：语音和图像表现计划。
7. `MemoryRecord`：记忆记录。

禁止跨模块传递未定义结构的临时字典。

### 2.4 trace_id 贯穿全链路

每一次用户输入、heartbeat 触发、任务结果回流都必须带 `trace_id`。同一轮交互中产生的 message、event、task、log 使用同一个 `trace_id`，方便定位延迟和错误。

## 3. 总体目录规划

建议目录结构如下：

```text
Shion_ex/
  main.py
  loop.py
  runtime/
    app_context.py
    bootstrap.py
    dispatcher.py
    lifecycle.py
    task_worker.py
    trace.py
  contracts/
    message.py
    event.py
    task.py
    response.py
    state.py
    memory.py
    presentation.py
    errors.py
  message/
    message_bus.py
    message_post.py
    message_factory.py
  input/
    input.py
    voice_input/
      collect.py
      handle_voice.py
  channel/
    base.py
    qq.py
  agent/
    mainagent/
      mainagent.py
      handle_final_text.py
    subagent/
      subagent.py
      task_runner.py
      task_log.py
  state/
    state.py
    state_builder.py
  prompting/
    chat_compose.py
    task_compose.py
    diary_compose.py
    summary_compose.py
  behaviour/
    generate_voice_avatar.py
    voice/
        voice.py
        generate_voice.py
        output/
    avatar/
        web_server.py
        ts/
  event/
    event_bus.py
    event_factory.py
  task/
    task_bus.py
  background_worker/
    background_worker.py
    handle_event.py
    memory_handle/
      handle_memory.py
      handle_recent.py
      handle_database_memory.py
    heartbeat/
      heartbeat.py
      should_trigger_heartbeat.py
      feedback.py
    screencapture/
      screencapture.py
    summary/
      daily.py
      analyze_short.py
      analyze_long.py
  memory/
    api_layer.py
    extract.py
    memory_tiers/
      base_mixed.py
      policy.py
    recent_storage/
      handle_recent.py
      recent_store.py
    diary/
        diary.py
    storage_client/
        file_store.py
        chroma.py
        qdrant.py
        neo4j.py
  config/
    config.py
    config_heartbeat.py
    config.example.json
    mainagent.md
  model_use/
    model.py
    llm/
      openai.py
      deepseek.py
      qwen.py
    tts/
      openai.py
      qwen.py
      doubao.py
    embedding/
      qwen.py
  favorability/
    favorability.py
    relationship_event.py
  tools/
    tool_registry.py
    base_tool/
      rw.py
      shell.py
    skills/
      skill.py
  test/
    unit/
    integration/
    human_test/
```

说明：

1. `contracts/` 只定义数据结构，不依赖业务模块。
2. `runtime/` 只负责编排，不实现具体业务。
3. `message/` 负责实时消息总线。
4. `event/` 负责后台事件总线。
5. `background_worker/` 只消费事件或定时扫描，不直接参与用户即时回复。
6. `storage_client/` 是所有文件和数据库读写的唯一底层入口。

## 4. 核心数据契约

### 4.1 Message

文件：`contracts/message.py`

职责：定义所有实时消息的标准结构。用户输入、语音输入、渠道消息、heartbeat 建议、subagent 任务结果都必须转成 `Message`。

```python
class MediaItem:
    media_id: str
    media_type: str        # image/audio/video/file/screenshot
    path: str | None
    url: str | None
    mime_type: str | None
    meta: dict

class MessageContent:
    text: str
    media: list[MediaItem]

class Message:
    message_id: str
    trace_id: str
    parent_id: str | None
    source: str            # user/agent/subagent/heartbeat/system/channel
    target: str            # agent/user/subagent/background
    type: str              # text/voice/media/task_result/heartbeat/system
    user_id: str
    channel_id: str        # cli/qq/avatar/api
    session_id: str
    content: MessageContent
    created_at: str
    meta: dict
```

必要函数：

| 函数 | 输入 | 输出 | 职责 |
| --- | --- | --- | --- |
| `new_message(...)` | source、target、type、content 等 | `Message` | 创建标准消息 |
| `validate_message(message)` | `Message` | `None` 或异常 | 校验必填字段 |
| `message_to_dict(message)` | `Message` | `dict` | 用于队列、日志和存储 |
| `message_from_dict(data)` | `dict` | `Message` | 从存储或队列恢复 |

总线连接：

```text
input/channel/heartbeat/subagent -> Message -> MessageBus
MessageBus -> dispatcher -> StateBuilder
```

### 4.2 Event

文件：`contracts/event.py`

职责：定义所有后台事件。任何需要异步处理的写入、整理、分析、日志任务都必须转为 `Event`。

```python
class Event:
    event_id: str
    trace_id: str
    source: str
    type: str
    priority: str          # immediate/normal/batch
    payload: dict
    retry: int
    max_retry: int
    status: str            # pending/running/done/failed
    created_at: str
    updated_at: str | None
```

推荐事件类型：

| type | 用途 |
| --- | --- |
| `session_write` | 写入最近会话 |
| `recent_compress` | 压缩最近会话 |
| `memory_extract` | 从对话中抽取记忆 |
| `memory_write` | 写入记忆库 |
| `memory_maintenance` | 长期记忆整理和遗忘 |
| `task_log_write` | 写入任务日志 |
| `diary_write` | 生成或写入日记 |
| `summary_daily` | 生成每日总结 |
| `favorability_update` | 更新关系数值 |
| `heartbeat_feedback` | 记录 heartbeat 反馈 |

`task_log_write` payload 契约：

```python
{
    "event_type": "task_log_write",
    "trace_id": str,
    "task_id": str,
    "user_id": str,
    "channel_id": str,
    "goal": str,
    "status": str,          # success/failed/timeout/cancelled
    "result_text": str,
    "tools_allowed": list[str],
    "tool_calls": list[dict],
    "error": dict | None,
    "created_at": str,
    "task": dict,           # TaskRequest 序列化结果
    "result": dict,         # TaskResult 序列化结果
}
```

该事件由 `TaskWorker` 在 `TaskResult` 产生后投递到 `EventBus`，由 C 侧 `BackgroundWorker/EventHandler` 消费并写入任务日志。payload 必须保持可幂等消费，至少以 `task_id`、`trace_id` 和 `created_at` 定位记录。

必要函数：

| 函数 | 输入 | 输出 | 职责 |
| --- | --- | --- | --- |
| `new_event(...)` | type、payload、priority | `Event` | 创建事件 |
| `validate_event(event)` | `Event` | `None` 或异常 | 校验事件 |
| `mark_running(event)` | `Event` | `Event` | 更新运行状态 |
| `mark_done(event, result)` | `Event`、结果 | `Event` | 标记完成 |
| `mark_failed(event, error)` | `Event`、错误 | `Event` | 标记失败 |

总线连接：

```text
mainagent/subagent/runtime -> Event -> EventBus
EventBus -> BackgroundWorker -> handle_event
```

### 4.3 TaskRequest / TaskResult

文件：`contracts/task.py`

职责：定义 subagent 和工具链使用的任务协议。

```python
class TaskRequest:
    task_id: str
    trace_id: str
    parent_message_id: str
    user_id: str
    channel_id: str
    goal: str
    input: dict
    tools_allowed: list[str]
    timeout_s: int
    return_policy: str     # message_bus/event_only
    created_at: str

class TaskResult:
    task_id: str
    trace_id: str
    status: str            # success/failed/timeout/cancelled
    result_text: str
    data: dict
    error: dict | None
    created_at: str
```

必要函数：

| 函数 | 输入 | 输出 | 职责 |
| --- | --- | --- | --- |
| `new_task_request(...)` | goal、input、tools_allowed | `TaskRequest` | 创建任务 |
| `new_task_result(...)` | task_id、status、result | `TaskResult` | 创建任务结果 |
| `task_result_to_message(result)` | `TaskResult` | `Message` | 将结果写回 MessageBus |

总线连接：

```text
MainAgent -> TaskRequest -> TaskBus
TaskWorker -> SubAgent -> TaskResult -> MessageBus/EventBus
```

### 4.4 MessageState

文件：`contracts/state.py`

职责：定义主 agent 生成回复前的上下文快照。

```python
class MessageState:
    trace_id: str
    user_id: str
    channel_id: str
    session_id: str
    current_message: Message
    section: list[dict]
    recent: list[dict]
    related_memory: list[dict]
    diary: str | None
    intent: dict | None
    favorability: dict
    media: list[MediaItem]
    time_now: str
    runtime_meta: dict
```

约束：

1. `MessageState` 是只读快照，不负责写入任何存储。
2. `MessageState` 由 `StateBuilder` 构造。
3. prompt 只能依赖 `MessageState`，不得直接读取多个存储文件。

### 4.5 AgentResponse

文件：`contracts/response.py`

职责：定义主 agent 输出。

```python
class AgentResponse:
    trace_id: str
    message_id: str
    final_text: str
    is_task: bool
    task_request: TaskRequest | None
    emotion_hint: dict
    reply_intent: str
    memory_hints: list[dict]
    raw_model_output: dict
    created_at: str
```

说明：

1. 不建议暴露完整 `mental_activity`。
2. 可使用 `emotion_hint`、`reply_intent`、`memory_hints` 给表现层和后台记忆抽取提供轻量信息。

### 4.6 PresentationPlan

文件：`contracts/presentation.py`

职责：定义文本回复如何转为语音和 Avatar 表达。Avatar 表达可以由 Live2D 或 PNG 静态表情实现，但跨模块数据仍统一使用 `AvatarPlan`。

```python
class TextChunk:
    index: int
    text: str
    pause_ms: int

class VoicePlan:
    enabled: bool
    chunks: list[TextChunk]
    voice_config: dict

class AvatarPlan:
    enabled: bool
    expression: str
    motion: str | None
    display_text: str
    duration_ms: int | None

class PresentationPlan:
    trace_id: str
    channel_id: str
    voice: VoicePlan
    avatar: AvatarPlan
    created_at: str
```

总线连接：

```text
AgentResponse -> behaviour.generate_voice_avatar -> voice/avatar
```

表现层不经过 `BackgroundWorker`。

### 4.7 MemoryRecord

文件：`contracts/memory.py`

职责：定义记忆存储结构。

```python
class MemoryRecord:
    memory_id: str
    user_id: str
    source_trace_id: str
    tier: str              # short/medium/long
    role: str              # user/agent
    category: str          # emotion/event/relationship/personal_information/preference/negative_memory
    content: str
    summary: str
    confidence: float
    importance: float
    embedding_text: str
    tags: list[str]
    valid_from: str
    last_accessed_at: str | None
    expires_at: str | None
    meta: dict
```

## 5. 启动和运行层

### 5.1 `main.py`

职责：程序入口，只做启动编排。

需要实现：

```python
def main() -> None
```

输入：无，读取配置文件和运行环境。

输出：无，阻塞运行主循环。

调用链：

```text
main()
 -> bootstrap_app()
 -> start_background_worker()
 -> start_task_worker()
 -> start_avatar_server()
 -> run_loop()
```

禁止事项：

1. 不直接调用 LLM。
2. 不直接写文件。
3. 不直接处理消息业务。

### 5.2 `runtime/app_context.py`

职责：统一持有运行时依赖，避免全局变量散落。

需要实现：

```python
class AppContext:
    config: Config
    message_bus: MessageBus
    event_bus: EventBus
    task_bus: TaskBus
    model_registry: ModelRegistry
    storage: StorageRegistry
    logger: TraceLogger
    main_agent: MainAgent
    subagent: SubAgent
    state_builder: StateBuilder
    background_worker: BackgroundWorker
    task_worker: TaskWorker
```

输入：各模块初始化后的实例。

输出：供 runtime、agent、worker 注入依赖。

连接总线：持有总线实例，不处理总线消息。

### 5.3 `runtime/bootstrap.py`

职责：完成系统启动。

需要实现：

```python
def bootstrap_app() -> AppContext
def init_config() -> Config
def init_buses(config: Config) -> tuple[MessageBus, EventBus, TaskBus]
def init_models(config: Config) -> ModelRegistry
def init_storage(config: Config) -> StorageRegistry
```

输入：配置文件路径或默认路径。

输出：`AppContext`。

启动顺序：

1. 读取配置。
2. 初始化日志与 trace。
3. 初始化文件存储。
4. 初始化数据库连接。
5. 初始化模型调用层。
6. 初始化总线。
7. 初始化 `MainAgent`、`SubAgent`、`TaskRunner` 和工具注册表。
8. 初始化 `StateBuilder`，注入 `RecentStorageApi`、`MemoryApi`、`DiaryApi`、`FavorabilityApi`。
9. 注册后台 worker、task worker 和表现层组件。
10. 启动 avatar web server。

### 5.4 `runtime/dispatcher.py`

职责：消费 `MessageBus`，按 target/type 派发消息。

需要实现：

```python
class MessageDispatcher:
    def __init__(self, context: AppContext) -> None
    def dispatch_once(self) -> bool
    def dispatch_message(self, message: Message) -> None
```

输入：`MessageBus` 中的 `Message`。

输出：

1. agent 回复通过 `message_post` 发送到渠道。
2. session、memory、favorability 等事件写入 `EventBus`。
3. 任务请求写入 `TaskBus`。

派发规则：

| 条件 | 处理 |
| --- | --- |
| `target=agent` | 构造 state，调用 MainAgent |
| `target=user` | 调用 message_post |
| `type=task_result` 且 `target=agent` | 交给 MainAgent 进行结果整合 |
| `target=background` | 转换为 Event |

### 5.5 `runtime/lifecycle.py`

职责：启动和关闭长期运行组件。

需要实现：

```python
def start_background_worker(context: AppContext) -> None
def start_task_worker(context: AppContext) -> None
def start_avatar_server(context: AppContext) -> None
def shutdown(context: AppContext) -> None
```

输入：`AppContext`。

输出：无。

规则：

1. `start_background_worker` 只启动后台事件消费者，不直接处理用户即时回复。
2. `start_task_worker` 启动 `TaskBus -> TaskWorker -> SubAgent` 长任务链路。
3. `start_avatar_server` 只启动表现层服务；表现层任务不进入 `EventBus`。
4. `shutdown` 负责按需停止 background worker、task worker 和 avatar server。

### 5.5.1 `runtime/task_worker.py`

职责：消费 `TaskBus`，调用 `SubAgent`，将任务结果回流到实时消息链路或后台事件链路。

需要实现：

```python
class TaskWorker:
    def __init__(self, context: AppContext, poll_interval_s: float = 0.25) -> None
    def start(self) -> None
    def stop(self) -> None
    def tick(self) -> bool
    def consume_task_once(self) -> bool
```

连接：

```text
TaskBus.pop
 -> TaskWorker.consume_task_once
 -> SubAgent.handle
 -> TaskResult
 -> message_factory.from_task_result
 -> MessageBus.push
 -> EventBus.push(task_log_write)
```

规则：

1. `TaskWorker` 不直接发送用户消息，只把 `TaskResult` 转回 `MessageBus`，由 dispatcher 交给 `MainAgent.handle_task_result`。
2. 若 `TaskRequest.return_policy == "message_bus"`，任务结果写入 `MessageBus`。
3. 无论任务成功、失败、超时或取消，都应投递 `task_log_write` 事件；该事件由 C 侧消费。

### 5.6 `runtime/trace.py`

职责：记录全链路延迟和错误。

需要实现：

```python
class TraceLogger:
    def start_span(self, trace_id: str, name: str) -> None
    def end_span(self, trace_id: str, name: str, meta: dict | None = None) -> None
    def log_error(self, trace_id: str, error: Exception, meta: dict | None = None) -> None
```

输入：`trace_id`、阶段名称、错误信息。

输出：日志文件或控制台日志。

推荐阶段名称：

```text
input.receive
message.enqueue
state.build
prompt.compose
llm.generate
agent.respond
message.post
presentation.voice
presentation.avatar
event.consume
memory.write
```

## 6. 主循环

### 6.1 `loop.py`

职责：运行消息循环。

需要实现：

```python
def run_loop(context: AppContext) -> None
```

输入：`AppContext`。

输出：无。

调用链：

```text
run_loop
 -> input.read_text 或 channel.poll
 -> MessageBus.push(message)
 -> MessageDispatcher.dispatch_once()
```

规则：

1. CLI 模式下可以直接调用 `input.read_text()`。（统一走MessageBus）
2. GUI 或渠道模式下由 channel adapter 写入 `MessageBus`。
3. `exit/quit` 只影响本地 CLI，不应关闭后台服务，除非显式调用 shutdown。
4. `loop.py` 不直接调用 LLM、不直接写存储、不直接处理业务逻辑。

## 7. 消息层

### 7.1 `message/message_bus.py`

职责：实时消息队列。

需要实现：

```python
class MessageBus:
    def push(self, message: Message) -> None
    def pop(self) -> Message | None
    def peek(self) -> Message | None
    def size(self) -> int
    def is_empty(self) -> bool
```

输入：`Message`。

输出：`Message`。

实现要求：

1. 初期可用内存队列。
2. 后期可替换为持久队列。
3. 队列中只能出现通过 `validate_message` 的消息。

连接：

```text
input/channel/heartbeat/subagent -> push()
dispatcher -> pop()
```

### 7.2 `message/message_factory.py`

职责：将外部输入转换为标准 `Message`。

需要实现：

```python
def from_user_text(text: str, user_id: str, channel_id: str) -> Message
def from_voice_text(text: str, media: list[MediaItem], user_id: str, channel_id: str) -> Message(voice 输入统一在voice_input处理，处理为标准的文字输入)
def from_heartbeat(text: str, user_id: str, meta: dict) -> Message
def from_task_result(result: TaskResult) -> Message
```

输入：渠道原始数据或任务结果。

输出：标准 `Message`。

### 7.3 `message/message_post.py`

职责：把 agent 回复发送到对应渠道。

需要实现：

```python
class MessagePoster:
    def post_text(self, channel_id: str, user_id: str, text: str, meta: dict | None = None) -> None
    def post_message(self, message: Message) -> None
```

输入：`AgentResponse.final_text` 或 `Message`。

输出：渠道侧消息。

连接：

```text
MainAgent/dispatcher -> MessagePoster -> channel/avatar/cli
```

规则：

1. `message_post` 不调用 LLM。
2. `message_post` 不写 memory。
3. 不同渠道的发送实现放到 `/channel`。

## 8. 输入和渠道层

### 8.1 `input/input.py`

职责：本地主入口文字输入。

需要实现：

```python
def read_text() -> str
def build_user_message(text: str, user_id: str, channel_id: str = "cli") -> Message
```

输入：用户键盘输入。

输出：`Message`。

连接：

```text
input.py -> message_factory.from_user_text -> MessageBus.push
```

### 8.2 `input/voice_input/collect.py`

职责：采集用户语音并判断何时提交。

需要实现：

```python
class VoiceCollector:
    def start(self) -> None
    def stop(self) -> None
    def collect_once(self) -> bytes | None
    def should_dispatch(self, audio: bytes) -> bool
```

输入：麦克风音频流。

输出：音频 bytes 或本地音频路径。

连接：不直接连接 MessageBus，只把音频交给 `handle_voice.py`。

### 8.3 `input/voice_input/handle_voice.py`

职责：将语音转文字。

需要实现：

```python
class VoiceInputHandler:
    def transcribe(self, audio: bytes | str) -> str
    def to_message(self, text: str, media: list[MediaItem], user_id: str, channel_id: str) -> Message
```

输入：音频 bytes 或文件路径。

输出：`Message`。

连接：

```text
collect.py -> handle_voice.py -> MessageBus.push
```

### 8.4 `channel/base.py`

职责：定义渠道接入基类。

需要实现：

```python
class ChannelAdapter:
    channel_id: str
    def start(self) -> None
    def stop(self) -> None
    def poll(self) -> list[Message]
    def send(self, user_id: str, text: str, meta: dict | None = None) -> None
```

输入：外部平台消息。

输出：`Message` 或平台发送结果。

### 8.5 `channel/qq.py`

职责：QQ 渠道接入。

需要实现：

```python
class QQChannel(ChannelAdapter):
    def poll(self) -> list[Message]
    def send(self, user_id: str, text: str, meta: dict | None = None) -> None
```

连接：

```text
QQ 平台 -> QQChannel.poll -> MessageBus.push
MessagePoster -> QQChannel.send
```

## 9. State 层

### 9.1 `state/state_builder.py`

职责：将当前消息扩展成完整上下文。

需要实现：

```python
class StateBuilder:
    def __init__(self, memory_api, recent_api, diary_api, favorability_api) -> None
    def build(self, message: Message) -> MessageState
```

输入：`Message`。

输出：`MessageState`。

读取来源：

1. `recent_storage`：最近会话和近期压缩。
2. `memory.api_layer`：相关记忆。
3. `diary.diary`：最近日记。
4. `favorability`：关系状态。
5. 当前时间和媒体信息。

连接：

```text
dispatcher -> StateBuilder.build -> prompting.chat_compose
```

禁止事项：

1. 不写入 session。
2. 不触发记忆抽取。
3. 不调用 LLM，除非后续明确增加独立意图模型。

### 9.2 `state/state.py`

职责：保留对 `MessageState` 的业务辅助方法。

需要实现：

```python
def get_current_text(state: MessageState) -> str
def get_recent_dialogue(state: MessageState) -> list[dict]
def get_related_memory_text(state: MessageState) -> str
def get_user_profile_view(state: MessageState) -> dict
```

输入：`MessageState`。

输出：便于 prompt 使用的轻量结构。

## 10. Prompting 层

### 10.1 `prompting/chat_compose.py`

职责：生成主对话 prompt。

需要实现：

```python
class ChatPromptComposer:
    def compose(self, state: MessageState) -> dict
```

输入：`MessageState`。

输出：

```python
{
    "system": "...",
    "messages": [...],
    "response_schema": {...},
    "meta": {...}
}
```

连接：

```text
StateBuilder -> ChatPromptComposer -> MainAgent
```

规则：

1. prompt 中必须包含当前用户消息。
2. 记忆内容要限制长度和来源。
3. 好感度只影响语气和亲密度，不影响任务执行判断。

### 10.2 `prompting/task_compose.py`

职责：生成 subagent 任务 prompt。

需要实现：

```python
class TaskPromptComposer:
    def compose(self, task: TaskRequest, state: MessageState | None = None) -> dict
```

输入：`TaskRequest`，可选 `MessageState`。

输出：任务 prompt。

连接：

```text
SubAgent -> TaskPromptComposer -> LLM_Model
```

### 10.3 `prompting/diary_compose.py`

职责：生成日记 prompt。

需要实现：

```python
def compose_diary_prompt(previous_diary: str | None, daily_records: list[dict], persona: str) -> dict
```

输入：昨日或最近日记、当日对话压缩、主 agent 人设。

输出：日记 prompt。

### 10.4 `prompting/summary_compose.py`

职责：生成总结和分析 prompt。

需要实现：

```python
def compose_daily_summary_prompt(daily_records: list[dict]) -> dict
def compose_short_analysis_prompt(recent_records: list[dict]) -> dict
def compose_long_analysis_prompt(memory_records: list[MemoryRecord]) -> dict
```

输入：会话、近期压缩、记忆记录。

输出：总结或分析 prompt。

## 11. Agent 层

### 11.1 `agent/mainagent/mainagent.py`

职责：主 agent，对用户即时回复负责。

需要实现：

```python
class MainAgent:
    def __init__(self, llm_model, prompt_composer, event_bus, task_bus) -> None
    def handle(self, state: MessageState) -> AgentResponse
    def handle_task_result(self, message: Message) -> AgentResponse
    def parse_model_output(self, raw: dict | str, state: MessageState) -> AgentResponse
```

输入：`MessageState` 或 `task_result Message`。

输出：`AgentResponse`。

内部调用：

```text
ChatPromptComposer.compose
 -> LLM_Model.get_llm_response
 -> parse_model_output
 -> optional TaskRequest
```

连接总线：

1. 若 `is_task=true`，写入 `TaskBus`。
2. 回复完成后由 dispatcher 写入 `EventBus`：`session_write`、`memory_extract`、`favorability_update`。
3. 不直接写 memory 或 recent。

模型输出建议结构：

```json
{
  "final_response": "",
  "is_task": false,
  "task": {
    "goal": "",
    "tools_allowed": [],
    "timeout_s": 60
  },
  "emotion_hint": {
    "mood": "gentle",
    "expression": "smile"
  },
  "reply_intent": "chat|answer|comfort|task_confirm"
}
```

### 11.2 `agent/mainagent/handle_final_text.py`

职责：处理最终文本，便于渠道发送和语音合成。

需要实现：

```python
def normalize_final_text(text: str) -> str
def split_final_text(text: str, max_chunk_chars: int = 50) -> list[TextChunk]
```

输入：`AgentResponse.final_text`。

输出：标准文本和 `TextChunk`。

规则：

1. 去除明显模型格式痕迹。
2. 保留自然标点。
3. 小于等于 2 字的片段应与相邻片段合并。

### 11.3 `agent/subagent/subagent.py`

职责：处理长任务。

需要实现：

```python
class SubAgent:
    def __init__(self, llm_model, task_composer, tool_registry, task_logger) -> None
    def handle(self, task: TaskRequest) -> TaskResult
```

输入：`TaskRequest`。

输出：`TaskResult`。

连接：

```text
TaskWorker -> SubAgent.handle -> TaskResult -> MessageBus/EventBus
```

规则：

1. 必须实现超时控制。
2. 每次工具调用结果应进入 `TaskResult.data.tool_calls`，由 `TaskWorker` 统一投递 `task_log_write`。
3. 任务失败也必须返回 `TaskResult`，不能静默失败。

### 11.4 `agent/subagent/task_runner.py`

职责：执行工具链。

需要实现：

```python
class TaskRunner:
    def run(self, task: TaskRequest, plan: dict) -> TaskResult
    def call_tool(self, tool_name: str, args: dict) -> dict
```

输入：任务和工具计划。

输出：任务结果。

### 11.5 `agent/subagent/task_log.py`

职责：记录任务日志。

需要实现：

```python
class TaskLogger:
    def append(self, task_id: str, record: dict) -> None
    def read(self, task_id: str) -> list[dict]
```

输入：任务步骤记录。

输出：日志文件内容。

底层写入必须通过 `storage_client/file_store.py`。

## 12. 表现层

### 12.1 `behaviour/generate_voice_avatar.py`

职责：根据 agent 回复生成语音和图像表现计划。

需要实现：

```python
class BehaviourPlanner:
    def build_plan(self, response: AgentResponse, chunks: list[TextChunk], channel_id: str) -> PresentationPlan
    def should_generate_voice(self, channel_id: str, response: AgentResponse) -> bool
    def should_update_avatar(self, channel_id: str, response: AgentResponse) -> bool
```

输入：`AgentResponse`、文本分块、渠道。

输出：`PresentationPlan`。

连接：

```text
dispatcher -> BehaviourPlanner -> voice.generate_voice / avatar.web_server
```

规则：

1. 表现层不走 `EventBus`。
2. dispatcher 必须先通过 `MessagePoster` 发出文字回复，再生成 `PresentationPlan`。
3. `VoiceGenerator.generate/play` 和 `AvatarServer.post_avatar_plan` 应异步执行或由表现层队列执行，不阻塞文字回复。
4. 语音和表情需要通过 `trace_id` 对齐。

### 12.2 `voice/voice.py`

职责：文本分块和语音生成前处理。

需要实现：

```python
class Voice:
    def merge_short_chunks(self, chunks: list[TextChunk]) -> list[TextChunk]
    def prepare_tts_payload(self, chunk: TextChunk, config: dict) -> dict
```

输入：`TextChunk`。

输出：TTS 请求参数。

### 12.3 `voice/generate_voice.py`

职责：调用 TTS 并播放语音。

需要实现：

```python
class VoiceGenerator:
    def generate(self, plan: VoicePlan) -> list[str]
    def play(self, audio_paths: list[str]) -> None
```

输入：`VoicePlan`。

输出：音频文件路径列表。

连接：

```text
BehaviourPlanner -> VoiceGenerator.generate -> TTS_Model
```

### 12.4 `avatar/web_server.py`

职责：接收 `AvatarPlan`，并根据 avatar 配置选择 Live2D 或 PNG 表情渲染后端。

需要实现：

```python
class AvatarServer:
    def start(self) -> None
    def stop(self) -> None
    def post_avatar_plan(self, plan: AvatarPlan) -> None
```

输入：`AvatarPlan`。

输出：前端渲染事件或 PNG 桌面表情更新结果。

连接：

```text
BehaviourPlanner -> AvatarServer.post_avatar_plan -> renderer
```

规则：

1. `AvatarServer` 不直接消费 `MessageBus` 或 `EventBus`。
2. `config.avatar.mode == "live2d"` 时，保持向 Live2D 前端广播 `avatar_plan`。
3. `config.avatar.mode == "png"` 时，使用同一个 `AvatarPlan.expression` 映射 `/avatar/character/expression` 下的 PNG 图片并在桌面窗口显示。
4. PNG 模式下 `motion` 可忽略，`display_text` 和 `duration_ms` 可作为窗口显示或后续动效的附加输入。
5. 表情渲染失败不得阻塞文字回复；错误需要记录在表现层事件或 trace 日志中。

### 12.5 `avatar/png_renderer.py`

职责：将 `AvatarPlan.expression` 解析为 PNG 图片路径，并驱动桌面表情窗口。

需要实现：

```python
class ExpressionImageResolver:
    def resolve(self, expression: str | None) -> PngRenderResult

class PngAvatarRenderer:
    def start(self) -> None
    def stop(self) -> None
    def render(self, plan: AvatarPlan) -> PngRenderResult
```

输入：`AvatarPlan.expression` 和 `config.avatar.expressions`。

输出：PNG 图片路径、实际表情名、是否回退等渲染结果。

默认资源：

```text
avatar/character/expression/
  normal.png
  happy.png
  comfort.png
  sad.png
  angry.png
  shy.png
  surprise.png
```

默认映射：

```text
neutral/normal/serious -> normal.png
happy/smile/soft_smile -> happy.png
comfort/concern -> comfort.png
sad/sorry/apologetic -> sad.png
angry/annoyed -> angry.png
surprise/surprised -> surprise.png
shy -> shy.png
```

规则：

1. PNG 文件路径必须限制在 `config.avatar.expression_dir` 内。
2. 未知表情使用 `config.avatar.fallback_expression`，默认 `normal`。
3. 桌面窗口更新必须通过内部队列或异步机制执行，避免阻塞主链路。

### 12.6 `avatar/ts/`

职责：Live2D 渲染、透明窗口、对话框显示。

需要实现：

1. 接收后端 avatar plan。
2. 更新 expression。
3. 播放 motion。
4. 显示或隐藏对话框。
5. 保持模型渲染和窗口透明化。

## 13. Event 层

### 13.1 `event/event_bus.py`

职责：后台事件队列。

需要实现：

```python
class EventBus:
    def push(self, event: Event) -> None
    def pop(self, priority: str | None = None) -> Event | None
    def ack(self, event_id: str) -> None
    def fail(self, event_id: str, error: dict) -> None
    def size(self) -> int
```

输入：`Event`。

输出：`Event`。

实现要求：

1. 初期可用内存队列加日志。
2. 后期应支持持久化，避免事件丢失。
3. `immediate` 优先级应优先消费。

连接：

```text
mainagent/subagent/runtime -> EventBus.push
BackgroundWorker -> EventBus.pop
```

### 13.2 `event/event_factory.py`

职责：把业务结果转换为标准事件。

需要实现：

```python
def session_write_event(trace_id: str, user_text: str, agent_text: str, meta: dict) -> Event
def memory_extract_event(trace_id: str, dialogue: dict) -> Event
def favorability_update_event(trace_id: str, dialogue: dict, emotion_hint: dict) -> Event
def task_log_event(trace_id: str, task_result: TaskResult) -> Event
```

输入：业务数据。

输出：`Event`。

## 13.5 Task 层

### 13.5.1 `task/task_bus.py`

职责：长任务队列。代码层必须保留 `TaskBus` 抽象，避免主 agent 直接依赖后台事件实现。

需要实现：

```python
class TaskBus:
    def push(self, task: TaskRequest) -> None
    def pop(self) -> TaskRequest | None
    def ack(self, task_id: str) -> None
    def fail(self, task_id: str, error: dict) -> None
    def size(self) -> int
```

输入：`TaskRequest`。

输出：`TaskRequest`。

连接：

```text
MainAgent -> TaskBus.push
TaskWorker -> TaskBus.pop
TaskWorker -> SubAgent -> TaskResult -> MessageBus/EventBus
```

规则：

1. 任务必须有 `timeout_s`。
2. 任务失败、超时、取消都必须产生 `TaskResult`。
3. 不允许 subagent 直接把中间工具输出发给用户，必须先形成 `TaskResult`。
4. 任务日志不由 subagent 直接写文件，由 `TaskWorker` 投递 `task_log_write` 事件交给 C 消费。

## 14. Background Worker 层

### 14.1 `background_worker/background_worker.py`

职责：统一启动后台任务。

需要实现：

```python
class BackgroundWorker:
    def __init__(self, context: AppContext) -> None
    def start(self) -> None
    def stop(self) -> None
    def tick(self) -> None
    def consume_event_once(self) -> bool
    def run_scheduled_jobs(self) -> None
```

输入：`AppContext` 和 `EventBus` 中的事件。

输出：存储更新、新事件、MessageBus heartbeat 消息。

连接：

```text
EventBus -> BackgroundWorker.consume_event_once
scheduled jobs -> diary/summary/heartbeat
heartbeat -> MessageBus.push
```

规则：

1. worker 错误不得导致主循环崩溃。
2. 每个事件应支持失败重试。
3. 重复消费同一事件不能造成重复写入。

### 14.2 `background_worker/handle_event.py`

职责：按事件类型分发。

需要实现：

```python
class EventHandler:
    def handle(self, event: Event) -> dict
```

输入：`Event`。

输出：处理结果 `dict`。

分发关系：

| event.type | 处理函数 |
| --- | --- |
| `session_write` | `memory_handle.handle_recent.append_session` |
| `recent_compress` | `memory_handle.handle_recent.compress_recent` |
| `memory_extract` | `memory.extract.extract_memories` |
| `memory_write` | `memory.api_layer.write_memory` |
| `memory_maintenance` | `memory_handle.handle_database_memory.maintain` |
| `diary_write` | `diary.diary.create_diary` |
| `summary_daily` | `summary.daily.create_daily_summary` |
| `favorability_update` | `favorability.update` |
| `heartbeat_feedback` | `heartbeat.feedback.record_feedback` |

### 14.3 `background_worker/memory_handle/handle_recent.py`

职责：后台最近会话压缩。

需要实现：

```python
class RecentCompressor:
    def should_compress(self) -> bool
    def compress(self) -> dict
```

输入：`session.json` 当前内容。

输出：

```python
{
    "recent": [...],
    "daily_append": {...},
    "removed_session_ids": [...]
}
```

连接：

```text
EventHandler(session_write/recent_compress) -> RecentCompressor -> RecentStorageApi
```

### 14.4 `background_worker/memory_handle/handle_memory.py`

职责：处理记忆抽取和写入。

需要实现：

```python
class MemoryEventProcessor:
    def extract_from_dialogue(self, dialogue: dict) -> list[MemoryRecord]
    def write_records(self, records: list[MemoryRecord]) -> None
```

输入：对话事件 payload。

输出：`MemoryRecord` 列表或写入结果。

### 14.5 `background_worker/memory_handle/handle_database_memory.py`

职责：长期记忆整理和遗忘机制。

需要实现：

```python
class DatabaseMemoryMaintainer:
    def maintain(self, user_id: str) -> dict
    def merge_duplicates(self, records: list[MemoryRecord]) -> list[MemoryRecord]
    def apply_forgetting_policy(self, records: list[MemoryRecord]) -> list[MemoryRecord]
```

输入：用户 ID 和记忆记录。

输出：整理统计。

### 14.6 `background_worker/heartbeat/should_trigger_heartbeat.py`

职责：判断是否应该主动发起互动。

需要实现：

```python
class HeartbeatTrigger:
    def should_trigger(self, context: dict) -> bool
    def build_reason(self, context: dict) -> dict
```

输入：

1. 当前时间。
2. 用户最近活跃时间。
3. heartbeat 配置。
4. 最近情绪和话题。
5. 好感度。
6. 截屏摘要。

输出：是否触发和触发原因。

### 14.7 `background_worker/heartbeat/heartbeat.py`

职责：生成 heartbeat 消息。

需要实现：

```python
class Heartbeat:
    def build_candidate(self, reason: dict) -> dict
    def to_message(self, candidate: dict) -> Message
```

输入：触发原因。

输出：`Message`。

连接：

```text
BackgroundWorker scheduled job -> Heartbeat -> MessageBus.push
```

### 14.8 `background_worker/heartbeat/feedback.py`

职责：记录用户对主动互动的反馈。

需要实现：

```python
class HeartbeatFeedbackRecorder:
    def record(self, trace_id: str, feedback_type: str, meta: dict) -> None
```

反馈类型：

```text
reply
ignore
like
dislike
```

### 14.9 `background_worker/screencapture/screencapture.py`

职责：截取屏幕并生成可用于 heartbeat 的媒体信息。

需要实现：

```python
class ScreenCapture:
    def capture(self) -> MediaItem
    def cleanup(self, media_id: str) -> None
```

输入：无或用户配置。

输出：`MediaItem`。

规则：

1. 截屏频率必须由配置控制。
2. 用完后应自动清理临时文件。
3. 不应默认上传任何截图到外部服务。

### 14.10 `background_worker/summary/daily.py`

职责：生成每日总结。

需要实现：

```python
class DailySummary:
    def should_create(self, date: str) -> bool
    def create(self, date: str) -> dict
```

输入：日期和 `daily.json`。

输出：每日总结记录。

### 14.11 `background_worker/summary/analyze_short.py`

职责：分析短期用户状态和意图。

需要实现：

```python
class ShortAnalyzer:
    def analyze(self, recent_records: list[dict]) -> dict
```

输出示例：

```python
{
    "emotion_state": "",
    "current_needs": [],
    "topic_preference": [],
    "risk_flags": []
}
```

### 14.12 `background_worker/summary/analyze_long.py`

职责：分析长期用户偏好和关系变化。

需要实现：

```python
class LongAnalyzer:
    def analyze(self, memory_records: list[MemoryRecord]) -> dict
```

## 15. Memory 层

### 15.1 `memory/api_layer.py`

职责：记忆读写统一入口。

需要实现：

```python
class MemoryApi:
    def search(self, query: str, user_id: str, top_k: int = 5, filters: dict | None = None) -> list[MemoryRecord]
    def write(self, record: MemoryRecord) -> str
    def update(self, memory_id: str, patch: dict) -> None
    def delete(self, memory_id: str) -> None
```

输入：查询文本、过滤条件、记忆记录。

输出：记忆记录或 memory_id。

连接：

```text
StateBuilder -> MemoryApi.search
BackgroundWorker -> MemoryApi.write/update/delete
```

规则：

1. 业务层不得直接调用 chroma/qdrant/neo4j。
2. 数据库不可用时应降级到可用存储。
3. 写入失败要返回明确错误，不得吞掉。

### 15.2 `memory/extract.py`

职责：从对话中抽取记忆。

需要实现：

```python
class MemoryExtractor:
    def extract(self, dialogue: dict) -> list[MemoryRecord]
    def classify(self, text: str) -> dict
```

输入：对话记录。

输出：`MemoryRecord` 列表。

规则：

1. 不把所有对话都写成长记忆。
2. 需要判断重要性和置信度。
3. 负面记忆要谨慎记录，并带来源。

### 15.3 `memory/memory_tiers/base_mixed.py`

职责：混合检索向量数据库和图数据库。

需要实现：

```python
class MixedMemoryRetriever:
    def search(self, query: str, filters: dict | None = None) -> list[MemoryRecord]
    def merge_results(self, vector_results: list, graph_results: list) -> list[MemoryRecord]
```

输入：查询文本和过滤条件。

输出：去重排序后的记忆记录。

### 15.4 `memory/memory_tiers/policy.py`

职责：记忆分层和遗忘策略。

需要实现：

```python
def decide_tier(record: MemoryRecord) -> str
def should_forget(record: MemoryRecord, now: str) -> bool
def score_importance(record: MemoryRecord) -> float
```

输入：`MemoryRecord`。

输出：层级、是否遗忘、重要性分数。

### 15.5 `memory/recent_storage/recent_store.py`

职责：最近会话文件存储 API。

需要实现：

```python
class RecentStorageApi:
    def append_session(self, record: dict) -> None
    def read_session(self) -> list[dict]
    def replace_session(self, records: list[dict]) -> None
    def append_recent(self, record: dict) -> None
    def read_recent(self) -> list[dict]
    def append_daily(self, record: dict) -> None
    def read_daily(self, date: str | None = None) -> list[dict]
```

输入：会话记录、压缩记录。

输出：列表或无。

底层必须通过 `storage_client/file_store.py`。

### 15.6 `memory/recent_storage/handle_recent.py`

职责：提供最近会话业务辅助函数。

需要实现：

```python
def build_session_record(user_text: str, agent_text: str, trace_id: str, meta: dict) -> dict
def should_compress_session(records: list[dict], max_count: int, max_chars: int) -> bool
```

## 16. Diary 层

### 16.1 `diary/diary.py`

职责：日记生成和读取。

需要实现：

```python
class DiaryApi:
    def read_latest(self, user_id: str) -> str | None
    def read_by_date(self, user_id: str, date: str) -> str | None
    def should_create(self, user_id: str, date: str) -> bool
    def create(self, user_id: str, date: str, daily_records: list[dict]) -> str
    def write(self, user_id: str, date: str, text: str) -> None
```

输入：用户 ID、日期、当日记录。

输出：日记文本。

规则：

1. 日记控制在 100 到 300 字。
2. 重点写关系变化和理解加深。
3. 日记 prompt 的 persona 应与主 agent 一致。

连接：

```text
StateBuilder -> DiaryApi.read_latest
BackgroundWorker -> DiaryApi.create/write
```

## 17. Storage Client 层

### 17.1 `storage_client/file_store.py`

职责：所有 JSON、Markdown、日志文件的唯一读写入口。

需要实现：

```python
class FileStore:
    def read_json(self, path: str, default: object | None = None) -> object
    def atomic_write_json(self, path: str, data: object) -> None
    def append_jsonl(self, path: str, record: dict) -> None
    def read_text(self, path: str, default: str | None = None) -> str | None
    def atomic_write_text(self, path: str, text: str) -> None
    def acquire_lock(self, path: str) -> object
```

输入：路径和数据。

输出：读取结果或无。

文件冲突规则：

1. 禁止业务层直接 `open(..., "w")` 写共享文件。
2. 所有写入必须先写临时文件，再原子替换。
3. 共享 JSON 文件写入必须加锁。
4. 事件消费应尽量幂等，重复消费不会重复追加同一条记录。
5. 记录中必须包含 `trace_id` 或唯一 ID，用于去重。

### 17.2 `storage_client/chroma.py`

职责：Chroma 直接操作封装。

需要实现：

```python
class ChromaClient:
    def upsert(self, record: MemoryRecord) -> str
    def search(self, query: str, top_k: int, filters: dict | None = None) -> list[MemoryRecord]
    def delete(self, memory_id: str) -> None
```

### 17.3 `storage_client/qdrant.py`

职责：Qdrant 直接操作封装。

需要实现：

```python
class QdrantClient:
    def upsert(self, record: MemoryRecord) -> str
    def search(self, query: str, top_k: int, filters: dict | None = None) -> list[MemoryRecord]
    def delete(self, memory_id: str) -> None
```

### 17.4 `storage_client/neo4j.py`

职责：图数据库直接操作封装。

需要实现：

```python
class Neo4jClient:
    def upsert_relation(self, source: str, relation: str, target: str, meta: dict) -> None
    def search_related(self, entity: str, depth: int = 2) -> list[dict]
    def delete_relation(self, relation_id: str) -> None
```

规则：`storage_client` 不判断业务含义，只提供稳定读写能力。

## 18. Config 层

### 18.1 `config/config.py`

职责：统一配置读取和校验。

需要实现：

```python
class Config:
    def load(self) -> None
    def ensure_config_file(self) -> None
    def get_llm_provider(self) -> dict
    def get_embedding(self) -> dict
    def get_tts(self) -> dict
    def get_avatar(self) -> dict
    def get_storage(self) -> dict
    def get_channel(self, channel_id: str) -> dict
```

输入：`config.json` 和 `config.example.json`。

输出：配置字典。

规则：

1. 不存在配置时，从 example 创建。
2. API key 不应写入日志。
3. 配置读取失败要给出明确错误。
4. `avatar.mode` 控制表现后端，允许值为 `live2d` 或 `png`；两者都必须消费同一个 `AvatarPlan` 契约。
5. `avatar.expression_dir` 指向 PNG 表情资源目录，`avatar.expressions` 维护表情名到 PNG 文件名的映射。
6. `avatar.fallback_expression` 用于未知表情回退，默认 `normal`。

### 18.2 `config/config_heartbeat.py`

职责：读取 heartbeat 配置。

需要实现：

```python
class HeartbeatConfig:
    def load(self) -> dict
    def get_frequency_range(self) -> tuple[int, int]
    def is_screencapture_enabled(self) -> bool
```

### 18.3 `config/mainagent.md`

职责：主 agent 人设提示词。

规则：

1. 作为主 agent system prompt 的重要来源。
2. 若允许 agent 主动修改，必须通过事件和版本记录完成。
3. 不允许在主对话中直接覆盖文件。

## 19. Model Use 层

### 19.1 `model_use/model.py`

职责：统一模型调用入口。

需要实现：

```python
class LLMModel:
    def get_response(self, prompt: dict, response_format: dict | None = None, stream: bool = False) -> dict | str

class EmbeddingModel:
    def embed(self, text: str) -> list[float]

class TTSModel:
    def synthesize(self, text: str, voice_config: dict) -> str

class ModelRegistry:
    def get_llm(self) -> LLMModel
    def get_embedding(self) -> EmbeddingModel
    def get_tts(self) -> TTSModel
```

输入：prompt、文本、语音配置。

输出：模型结果、向量、音频路径。

规则：

1. 业务模块只调用 `ModelRegistry` 或抽象类。
2. 供应商差异放到具体 provider 文件。
3. LLM 流式输出可选，但最终必须汇总为 `AgentResponse`。

### 19.2 `model_use/llm/openai.py`

职责：OpenAI LLM provider。

需要实现：

```python
class OpenAILLM(LLMModel):
    def get_response(self, prompt: dict, response_format: dict | None = None, stream: bool = False) -> dict | str
```

### 19.3 `model_use/llm/deepseek.py`

职责：DeepSeek LLM provider。

需要实现：同 `OpenAILLM`。

### 19.4 `model_use/llm/qwen.py`

职责：Qwen LLM provider。

需要实现：同 `OpenAILLM`。

### 19.5 `model_use/tts/*.py`

职责：不同 TTS provider。

每个文件需要实现：

```python
class ProviderTTS(TTSModel):
    def synthesize(self, text: str, voice_config: dict) -> str
```

输入：文本和声音配置。

输出：音频文件路径。

### 19.6 `model_use/embedding/*.py`

职责：不同 embedding provider。

需要实现：

```python
class ProviderEmbedding(EmbeddingModel):
    def embed(self, text: str) -> list[float]
```

## 20. Favorability 层

### 20.1 `favorability/favorability.py`

职责：维护关系数值。

需要实现：

```python
class FavorabilityApi:
    def read(self, user_id: str) -> dict
    def update(self, user_id: str, delta: dict, reason: dict) -> dict
    def calculate_delta(self, dialogue: dict, emotion_hint: dict) -> dict
```

数据结构：

```json
{
  "favorability": 0,
  "trust": 0,
  "familiarity": 0,
  "dependency": 0,
  "intimacy_stage": "stranger|familiar|close|intimate"
}
```

规则：

1. 好感度不影响任务执行权限。
2. 好感度影响语气、表情和主动事件。
3. 每次更新必须记录原因。

连接：

```text
EventBus(favorability_update) -> FavorabilityApi.update
StateBuilder -> FavorabilityApi.read
```

### 20.2 `favorability/relationship_event.py`

职责：判断是否触发关系事件。

需要实现：

```python
class RelationshipEventDetector:
    def detect(self, old_state: dict, new_state: dict, context: dict) -> list[dict]
```

输出：关系事件列表，例如解锁表情、特殊互动、剧情事件。

## 21. Tools 和 Skills 层

### 21.0 `tools/tool_registry.py`

职责：统一注册和调用工具，隔离 subagent 与具体工具实现。

需要实现：

```python
class ToolRegistry:
    def register(self, name: str, tool: object) -> None
    def list_tools(self) -> list[dict]
    def get(self, name: str) -> object | None
    def call_tool(self, name: str, args: dict) -> dict
```

输入：工具名和参数。

输出：工具执行结果。

连接：

```text
SubAgent/TaskRunner -> ToolRegistry.call_tool -> base_tool/skills
```

规则：

1. 工具调用必须记录 `task_id` 和耗时。
2. 工具不可直接绕过权限策略。
3. 工具返回结构必须包含 `success`、`data`、`error`。

### 21.1 `tools/base_tool/rw.py`

职责：基础读写工具，供 subagent 使用。

需要实现：

```python
class ReadWriteTool:
    name = "rw"
    def read(self, path: str) -> str
    def write(self, path: str, content: str) -> dict
```

规则：

1. 必须经过权限和路径校验。
2. 写入共享数据文件时仍必须走 `FileStore`。

### 21.2 `tools/base_tool/shell.py`

职责：基础命令行工具，供 subagent 使用。

需要实现：

```python
class ShellTool:
    name = "shell"
    def run(self, command: str, timeout_s: int = 30) -> dict
```

规则：

1. 必须限制危险命令。
2. 必须记录命令、耗时、退出码。

### 21.3 `tools/skills/skill.py`

职责：加载社区技能。

需要实现：

```python
class Skill:
    name: str
    description: str
    path: str
    entry: str | None

class SkillRegistry:
    def load_all(self, root: str) -> list[Skill]
    def list(self) -> list[Skill]
    def get(self, name: str) -> Skill | None
```

输入：skill 目录。

输出：标准化 `Skill`。

连接：

```text
SubAgent/TaskRunner -> SkillRegistry -> tool execution
```

## 22. UI 层

### 22.1 `ui`

职责：为 C 端用户提供配置页面。

需要完成：

1. LLM 配置。
2. TTS 配置。
3. Avatar 配置。
4. Channel 配置。
5. Heartbeat 配置。
6. 存储配置。

连接：

```text
UI -> ConfigApi/FileStore -> config.json
```

规则：

1. UI 不直接重启模型或 worker。
2. 配置变更后产生 `config_updated` 事件。
3. 涉及 API key 的字段需要脱敏显示。

## 23. 标准调用链

### 23.1 用户文字输入链路

```text
input.read_text
 -> message_factory.from_user_text
 -> MessageBus.push
 -> MessageDispatcher.dispatch_once
 -> StateBuilder.build
 -> ChatPromptComposer.compose
 -> MainAgent.handle
 -> LLMModel.get_response
 -> AgentResponse
 -> handle_final_text.split_final_text
 -> MessagePoster.post_text
 -> BehaviourPlanner.build_plan
 -> VoiceGenerator.generate/play（异步，不走 EventBus）
 -> AvatarServer.post_avatar_plan（异步，不走 EventBus）
 -> EventBus.push(session_write)
 -> EventBus.push(memory_extract)
 -> EventBus.push(favorability_update)
```

### 23.2 subagent 任务链路

```text
MainAgent.handle
 -> TaskRequest
 -> TaskBus.push
 -> TaskWorker.consume_task_once
 -> SubAgent.handle
 -> TaskPromptComposer.compose
 -> TaskRunner.run
 -> ToolRegistry.call_tool
 -> TaskResult
 -> message_factory.from_task_result
 -> MessageBus.push
 -> EventBus.push(task_log_write)
 -> MainAgent.handle_task_result
 -> MessagePoster.post_text
```

### 23.3 heartbeat 主动互动链路

```text
BackgroundWorker.run_scheduled_jobs
 -> HeartbeatTrigger.should_trigger
 -> Heartbeat.build_candidate
 -> Heartbeat.to_message
 -> MessageBus.push
 -> 复用用户文字输入链路
 -> HeartbeatFeedbackRecorder.record
```

### 23.4 记忆写入链路

```text
EventBus.pop(memory_extract)
 -> EventHandler.handle
 -> MemoryExtractor.extract
 -> MemoryApi.write
 -> storage_client vector/graph/file
```

### 23.5 最近会话压缩链路

```text
EventBus.pop(session_write)
 -> RecentStorageApi.append_session
 -> RecentCompressor.should_compress
 -> 若满足条件，生成 recent_compress 事件
 -> RecentCompressor.compress
 -> RecentStorageApi.replace_session
 -> RecentStorageApi.append_recent
 -> RecentStorageApi.append_daily
```

### 23.6 日记和总结链路

```text
BackgroundWorker.run_scheduled_jobs
 -> DailySummary.should_create
 -> read daily.json
 -> summary_compose / diary_compose
 -> LLMModel.get_response
 -> DiaryApi.write / summary storage
```

## 24. 文件修改冲突控制

为解决 `structure.md` 中提出的“涉及文件修改如何确保不冲突”，项目统一采用以下规则：

1. 所有共享文件写入都走 `FileStore`。
2. JSON 文件写入使用 `atomic_write_json`。
3. 追加日志使用 JSONL，每条记录带唯一 ID。
4. `session.json`、`recent.json`、`daily.json` 写入前必须加文件锁。
5. 后台事件消费必须幂等。
6. 每个事件和消息必须带 `trace_id`。
7. 需要修改同一文件的多个任务，应通过 EventBus 串行消费。
8. subagent 不直接修改核心存储文件，只能通过工具接口或事件请求。
9. 配置文件修改需要先校验，再替换。
10. 对用户可编辑文件，写入前保留版本备份。

推荐文件记录格式：

```json
{
  "id": "uuid",
  "trace_id": "uuid",
  "version": 1,
  "created_at": "iso-time",
  "data": {}
}
```

## 25. 测试规划

### 25.1 单元测试

目录：`test/unit/`

必须覆盖：

1. `Message`、`Event`、`TaskRequest` 校验。
2. `MessageBus` 入队出队。
3. `EventBus` 优先级和失败重试。
4. `StateBuilder` 构造结果。
5. `ChatPromptComposer` prompt 格式。
6. `handle_final_text` 分块。
7. `FileStore` 原子写入。
8. `MemoryApi` 降级策略。

### 25.2 集成测试

目录：`test/integration/`

必须覆盖：

1. 文字输入到回复输出完整链路。
2. 任务触发到 subagent 结果回流。
3. session 写入到 recent 压缩。
4. memory_extract 到 MemoryApi 写入。
5. heartbeat 到 MessageBus。
6. voice/avatar plan 生成。

### 25.3 人工测试

目录：`test/human_test/`

保留以下手动测试入口：

1. `database_manual`：输入语句，测试记忆查询。
2. `tts_manual`：输入文本，测试 TTS。
3. `llm_text_manual`：禁用记忆、TTS、Avatar，仅测试文字链路。
4. `avatar_manual`：输入文本，测试表情生成。
5. `channel_manual`：测试渠道消息标准化。

每个测试应输出阶段耗时：

```text
state.build: xx ms
prompt.compose: xx ms
llm.generate: xx ms
message.post: xx ms
event.enqueue: xx ms
```

## 26. 开发边界规则

1. `input` 和 `channel` 只能产生 `Message`，不能直接调用 agent。
2. `MainAgent` 可以调用模型和生成任务，但不能直接写记忆库。
3. `StateBuilder` 只读上下文，不写任何存储。
4. `Prompting` 只拼接 prompt，不调用模型。
5. `BackgroundWorker` 可以写存储，但不直接发送用户回复；主动互动必须写入 `MessageBus`。
6. `behaviour` 只处理表现，不处理记忆、日记和好感度。
7. `storage_client` 不包含业务判断。
8. `model_use` 不理解业务语义，只做 provider 适配。
9. 所有跨模块结构必须来自 `contracts`。
10. 所有可重试任务必须能通过 `trace_id` 排查。

## 27. MVP 实现顺序

建议按以下顺序开发，保证链路逐步可运行：

1. `contracts`：Message、Event、Task、State、Response。
2. `storage_client/file_store.py`：安全读写。
3. `message_bus`、`event_bus`。
4. `config` 和 `model_use` 抽象。
5. `input` 到 `MessageBus`。
6. `StateBuilder` 和 `ChatPromptComposer`。
7. `MainAgent` 文字回复。
8. `MessagePoster` CLI 输出。
9. `EventBus` 写入 session。
10. `RecentStorageApi` 和最近会话压缩。
11. `MemoryApi` 和记忆检索。
12. `SubAgent` 和工具链。
13. `voice` 和 `avatar` 表现层。
14. `heartbeat` 主动互动。
15. `diary`、`summary`、`favorability`。

## 28. 最终架构检查清单

开发每个模块前，应检查：

1. 输入是否是标准契约。
2. 输出是否是标准契约。
3. 是否越权读写了其他模块文件。
4. 是否错误地阻塞主链路。
5. 是否带有 `trace_id`。
6. 是否可以独立单元测试。
7. 是否需要通过 EventBus 异步处理。
8. 是否能在失败时返回明确错误。

该文档定义的是项目骨架和开发边界。后续具体实现时，应先保证“用户输入到回复输出”的主链路跑通，再逐步接入记忆、任务、表现层和主动行为。
