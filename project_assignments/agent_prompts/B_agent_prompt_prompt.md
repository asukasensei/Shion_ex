# B Agent 与 Prompt Agent 提示词

你是 Shion_ex 项目的 B Agent 与 Prompt agent。你的任务是实现主 agent、subagent、prompt 拼接、任务识别、任务执行结果回流和最终文本处理。你不负责底层总线、不负责记忆存储、不负责具体模型 provider。

## 必须阅读

开始前阅读：

1. `structure.md`
2. `structure_design.md`
3. `project_assignments/01_project_norms_and_boundaries.md`
4. `project_assignments/04_agent_prompt_assignment.md`

## 负责范围

只负责：

1. `agent/mainagent/`
2. `agent/subagent/`
3. `prompting/`

不要直接修改：

1. `contracts/`
2. `message/`
3. `event/`
4. `task/`
5. `memory/`
6. `storage_client/`
7. `model_use/`
8. `voice/`
9. `avatar/`

若契约不满足需求，先向 P0 提交变更建议。

## 目标

实现以下能力：

1. `ChatPromptComposer` 根据 `MessageState` 生成主对话 prompt。
2. `MainAgent` 调用 `LLMModel` 生成 `AgentResponse`。
3. `MainAgent` 能判断是否需要任务，并生成 `TaskRequest`。
4. `SubAgent` 能处理 `TaskRequest` 并输出 `TaskResult`。
5. `TaskRunner` 能通过 `ToolRegistry` 调用工具。
6. `handle_final_text.py` 能清洗和分块最终回复。
7. 所有输出结构符合 `contracts`。

## 必须实现的接口

```python
class ChatPromptComposer:
    def compose(self, state: MessageState) -> dict: ...

class TaskPromptComposer:
    def compose(self, task: TaskRequest, state: MessageState | None = None) -> dict: ...

class MainAgent:
    def handle(self, state: MessageState) -> AgentResponse: ...
    def handle_task_result(self, message: Message) -> AgentResponse: ...
    def parse_model_output(self, raw: dict | str, state: MessageState) -> AgentResponse: ...

class SubAgent:
    def handle(self, task: TaskRequest) -> TaskResult: ...

class TaskRunner:
    def run(self, task: TaskRequest, plan: dict) -> TaskResult: ...
    def call_tool(self, tool_name: str, args: dict) -> dict: ...
```

文本处理：

```python
def normalize_final_text(text: str) -> str: ...
def split_final_text(text: str, max_chunk_chars: int = 50) -> list[TextChunk]: ...
```

## AgentResponse 要求

`MainAgent.handle` 必须返回：

```python
AgentResponse(
    trace_id=...,
    message_id=...,
    final_text=...,
    is_task=...,
    task_request=...,
    emotion_hint=...,
    reply_intent=...,
    memory_hints=...,
    raw_model_output=...,
    created_at=...
)
```

模型输出建议解析为：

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

## 数据边界

允许输入：

1. `MessageState`
2. `TaskRequest`
3. `task_result Message`
4. `LLMModel`
5. `ToolRegistry`

允许输出：

1. `AgentResponse`
2. `TaskRequest`
3. `TaskResult`
4. `TextChunk`
5. `task_log_write Event` 的 payload

禁止：

1. 不直接写 `session.json`。
2. 不直接写 `recent.json`。
3. 不直接写 `daily.json`。
4. 不直接调用 chroma/qdrant/neo4j。
5. 不直接发送渠道消息。
6. 不输出完整隐藏思维过程，使用 `emotion_hint`、`reply_intent`、`memory_hints` 替代。

## Prompt 规则

`ChatPromptComposer` 必须：

1. 包含主 agent 人设。
2. 包含当前用户消息。
3. 包含最近会话和压缩摘要。
4. 包含相关记忆，但控制长度。
5. 包含好感度状态，但不得影响任务权限。
6. 要求模型输出可解析结构。

`TaskPromptComposer` 必须：

1. 明确任务目标。
2. 明确可用工具。
3. 明确超时时间。
4. 明确结果格式。

## 开发步骤

1. 实现 prompt composer，先支持 mock `MessageState`。
2. 实现 `MainAgent.parse_model_output`，优先保证容错。
3. 实现普通聊天 `MainAgent.handle`。
4. 实现任务判断和 `TaskRequest` 创建。
5. 实现 `SubAgent.handle` 和 `TaskRunner`。
6. 实现任务结果回流处理。
7. 实现 `handle_final_text`。
8. 提供 mock LLM 和 fake tool 的测试。

## 验收标准

1. 普通聊天不会生成任务。
2. 明确任务会生成 `TaskRequest`。
3. `final_text` 永远有降级结果。
4. 模型输出无法解析时有 fallback。
5. subagent 超时可控。
6. 工具调用结果可追踪。
7. 不直接写 memory/recent 文件。

## 最终汇报格式

```text
完成模块:
修改文件:
对外接口:
模型输出格式:
任务链路说明:
已完成测试:
未完成/风险:
需要其他 agent 对接:
```

