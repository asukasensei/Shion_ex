完成模块:
Prompt 拼接：ChatPromptComposer、TaskPromptComposer
主 Agent：模型调用、容错解析、任务识别、TaskRequest 创建、任务结果回流
SubAgent：任务处理、超时控制、工具执行
文本处理：清洗与 TextChunk 分块
任务日志 payload 构造
修改文件:
prompting/chat_compose.py
prompting/task_compose.py
agent/mainagent/mainagent.py
agent/mainagent/handle_final_text.py
agent/subagent/subagent.py
agent/subagent/task_runner.py
agent/subagent/task_log.py
相关 __init__.py
test/unit/test_agent_prompt.py
对外接口:
ChatPromptComposer.compose(state) -> dict
TaskPromptComposer.compose(task, state=None) -> dict
MainAgent.handle(state) -> AgentResponse
MainAgent.handle_task_result(message) -> AgentResponse
MainAgent.parse_model_output(raw, state) -> AgentResponse
SubAgent.handle(task) -> TaskResult
TaskRunner.run(task, plan) -> TaskResult
TaskRunner.call_tool(tool_name, args) -> dict
normalize_final_text(text) -> str
split_final_text(text, max_chunk_chars=50) -> list[TextChunk]
模型输出格式:
json



{
  "final_response": "",
  "is_task": false,
  "task": {
    "goal": "",
    "tools_allowed": [],
    "timeout_s": 60,
    "input": {}
  },
  "emotion_hint": {
    "mood": "gentle",
    "expression": "smile"
  },
  "reply_intent": "chat",
  "memory_hints": []
}

任务链路说明:
MainAgent.handle 生成主 prompt，调用注入的 LLMModel，解析 JSON 或降级文本。
is_task=true 且 task.goal 有效时创建 TaskRequest，由现有 dispatcher 推入 TaskBus。
SubAgent.handle 生成任务 prompt 或读取显式 plan，在 timeout_s 内调用 TaskRunner。
TaskRunner 只调用 tools_allowed 内工具，并把每次工具调用写入 TaskResult.data["tool_calls"]。
TaskResult 回流成 task_result Message 后，MainAgent.handle_task_result 生成最终用户文本。
已完成测试:
python -B -m unittest discover -s test/unit -v
结果：20 个测试全部通过。
覆盖普通聊天不生成任务、明确任务生成 TaskRequest、模型输出 fallback、fake tool 调用、subagent timeout、最终文本清洗分块。
未完成/风险:
config/mainagent.md 尚未由 runtime 注入，当前 composer 使用默认 persona，可通过构造参数替换。
compileall 额外检查遇到 Windows __pycache__ 改名权限错误；单测用 -B 已验证源码可运行。
没有直接写 session.json、recent.json、daily.json，也没有直接调用 chroma/qdrant/neo4j。
需要其他 agent 对接:
A/runtime：把真实 MainAgent、SubAgent、TaskRunner 接入 bootstrap/dispatcher/task worker。
E/model/tools：提供真实 LLMModel.get_response 与 ToolRegistry.call_tool。
C/memory：消费 memory_hints 与 dispatcher 现有 memory_extract payload。
P0：确认主 persona 是否由 runtime 从 config/mainagent.md 注入。