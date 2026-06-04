# B Agent 与 Prompt 负责人任务书

负责范围：

1. `agent/mainagent/`
2. `agent/subagent/`
3. `prompting/`
4. 与任务判断、任务执行、模型回复解析相关的逻辑

目标：实现主对话生成、任务识别、subagent 长任务处理和 prompt 拼接。该负责人不直接写 memory、recent、diary 文件。

## 1. 必须完成的文件

| 文件 | 职责 |
| --- | --- |
| `prompting/chat_compose.py` | 根据 `MessageState` 生成主对话 prompt |
| `prompting/task_compose.py` | 根据 `TaskRequest` 生成任务 prompt |
| `prompting/diary_compose.py` | 生成日记 prompt |
| `prompting/summary_compose.py` | 生成总结和分析 prompt |
| `agent/mainagent/mainagent.py` | 主 agent 回复生成和任务判断 |
| `agent/mainagent/handle_final_text.py` | final_text 清洗和分块 |
| `agent/subagent/subagent.py` | 长任务处理 |
| `agent/subagent/task_runner.py` | 工具链执行 |
| `agent/subagent/task_log.py` | 任务日志接口 |

## 2. 数据边界

### 输入

| 来源 | 输入 |
| --- | --- |
| `StateBuilder` | `MessageState` |
| `TaskBus` | `TaskRequest` |
| `MessageBus` | `task_result Message` |
| `ModelRegistry` | `LLMModel` |
| `ToolRegistry` | 工具列表和工具调用结果 |

### 输出

| 输出 | 去向 |
| --- | --- |
| `AgentResponse` | `MessageDispatcher` |
| `TaskRequest` | `TaskBus` |
| `TaskResult` | `MessageBus` 或 `EventBus` |
| `TextChunk` | `BehaviourPlanner` |
| `task_log_write Event` | `EventBus` |

### 禁止

1. 不直接写 `session.json`。
2. 不直接写 `recent.json`。
3. 不直接写 `daily.json`。
4. 不直接调用 chroma/qdrant/neo4j。
5. 不直接发送渠道消息，必须交给 dispatcher 或 `MessagePoster`。

## 3. MainAgent 输出接口

```python
class MainAgent:
    def handle(self, state: MessageState) -> AgentResponse
    def handle_task_result(self, message: Message) -> AgentResponse
    def parse_model_output(self, raw: dict | str, state: MessageState) -> AgentResponse
```

`AgentResponse` 必须包含：

1. `trace_id`
2. `message_id`
3. `final_text`
4. `is_task`
5. `task_request`
6. `emotion_hint`
7. `reply_intent`
8. `memory_hints`
9. `raw_model_output`

模型输出推荐 schema：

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
  "reply_intent": "chat"
}
```

## 4. Prompt 设计职责

### `ChatPromptComposer`

输入：`MessageState`

输出：

```python
{
    "system": "...",
    "messages": [...],
    "response_schema": {...},
    "meta": {...}
}
```

要求：

1. 包含主 agent 人设，system读取为固定+用户自定义的.md文件。
2. 包含当前用户输入。
3. 包含最近会话和压缩摘要。
4. 包含相关记忆，但必须控制长度。
5. 包含好感度状态，但不得让好感度影响任务权限。
6. 明确要求模型输出可解析 JSON 或可恢复结构。

### `TaskPromptComposer`

输入：`TaskRequest`

输出：任务执行 prompt。

要求：

1. 明确任务目标。
2. 明确可用工具。
3. 明确超时时间。
4. 明确结果格式。

### `Diary/Summary Composer`

输入：daily/recent/memory 记录。

输出：日记或总结 prompt。

注意：这些 composer 只负责 prompt，不负责调用模型。

## 5. SubAgent 职责

```python
class SubAgent:
    def handle(self, task: TaskRequest) -> TaskResult
```

规则：

1. 必须尊重 `timeout_s`。
2. 必须只使用 `tools_allowed` 中允许的工具。
3. 工具结果必须进入任务日志。
4. 任何失败必须返回 `TaskResult(status="failed")`。
5. 超时必须返回 `TaskResult(status="timeout")`。

## 6. 文本分块职责

文件：`agent/mainagent/handle_final_text.py`

函数：

```python
def normalize_final_text(text: str) -> str
def split_final_text(text: str, max_chunk_chars: int = 50) -> list[TextChunk]
```

要求：

1. 去除模型输出格式痕迹。
2. 保留自然语气。
3. 小于50字，按标点优先分块。
4. 输出 `TextChunk`，供表现层使用。

## 7. 与其他人员的接口

| 对接对象 | 需要对方提供 | 提供给对方 |
| --- | --- | --- |
| A 核心运行时 | `MessageState`、`TaskBus`、`EventBus` | `AgentResponse`、`TaskRequest` |
| C 记忆后台 | `related_memory`、`favorability` | `memory_hints`、`memory_extract` payload |
| D 表现层 | `PresentationPlan` 所需字段 | `emotion_hint`、`TextChunk` |
| E 模型工具 | `LLMModel`、`ToolRegistry` | prompt、工具调用请求 |
| F 测试 | mock prompt 和 mock response | agent 单测入口 |

## 8. 验收清单

1. 普通聊天不会生成任务。
2. 明确任务会生成 `TaskRequest`。
3. `final_text` 永远有值，失败时也有降级回复。
4. 模型输出无法解析时有 fallback。
5. subagent 超时可控。
6. 工具调用结果可追踪。
7. 不直接写任何 memory/recent 文件。

