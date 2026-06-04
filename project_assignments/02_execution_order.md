# 总体执行顺序与里程碑

本文档用于项目负责人或总控 agent 安排开发节奏。开发顺序以“先跑通主链路，再扩展能力”为原则。

## 1. 阶段总览

| 阶段 | 目标 | 主要负责人 | 退出条件 |
| --- | --- | --- | --- |
| P1 | 建立公共契约和运行骨架 | A | contracts、bus、FileStore 可测试 |
| P2 | 跑通 CLI 文字对话链路 | A、B、E | 输入到回复输出完整可运行 |
| P3 | 接入会话写入和最近上下文 | A、C | session/recent 可读写和压缩 |
| P4 | 接入记忆检索和后台事件 | C | memory_extract、MemoryApi 可运行 |
| P5 | 接入 subagent 和工具链 | B、E | 任务触发、执行、结果回流 |
| P6 | 接入语音和 Live2D 表现层 | D | 文本回复可生成表现计划 |
| P7 | 接入 heartbeat、diary、summary、favorability | C、D | 主动互动和关系状态可运行 |
| P8 | 完成集成测试和性能观测 | F | 主链路、任务链路、后台链路验收 |

## 2. P1 公共契约和运行骨架

负责人：A 核心运行时负责人

任务：

1. 创建 `contracts` 下全部数据结构。
2. 创建 `storage_client/file_store.py`。
3. 创建 `message/message_bus.py`。
4. 创建 `event/event_bus.py`。
5. 创建 `task/task_bus.py`。
6. 创建 `runtime/app_context.py`、`runtime/bootstrap.py`、`runtime/trace.py`。

输入：

1. `structure_design.md` 第 4、5、7、13、17 节。

输出：

1. 可导入的契约类。
2. 可 push/pop 的三条总线。
3. 可原子读写的 `FileStore`。
4. 基础 trace 日志。

验收：

1. `Message`、`Event`、`TaskRequest` 校验通过。
2. 三条总线可以独立单测。
3. `FileStore.atomic_write_json` 可通过重复写入测试。

## 3. P2 CLI 文字主链路

负责人：A、B、E

任务：

1. `input/input.py` 读取 CLI 文本并生成 `Message`。
2. `message/message_factory.py` 转换标准消息。
3. `runtime/dispatcher.py` 消费消息。
4. `state/state_builder.py` 构造最小 `MessageState`。
5. `prompting/chat_compose.py` 生成最小 prompt。
6. `agent/mainagent/mainagent.py` 调用 mock 或真实 LLM。
7. `message/message_post.py` 输出到 CLI。

输入：

1. 用户文本。
2. mock config。
3. mock model。

输出：

1. CLI 中可看到 agent 文本回复。
2. trace 中可看到 `input.receive` 到 `message.post`。

验收：

```text
用户输入 "你好"
 -> MessageBus 有 Message
 -> MainAgent 返回 AgentResponse
 -> CLI 输出 final_text
```

## 4. P3 会话写入和最近上下文

负责人：A、C

任务：

1. `event/event_factory.py` 生成 `session_write`。
2. `background_worker/background_worker.py` 消费 EventBus。
3. `background_worker/handle_event.py` 分发事件。
4. `memory/recent_storage/recent_store.py` 写入 session。
5. `background_worker/memory_handle/handle_recent.py` 判断并压缩 recent。

输入：

1. `AgentResponse`
2. 用户消息文本
3. agent 回复文本

输出：

1. `session.json`
2. `recent.json`
3. `daily.json`

验收：

1. 每轮对话生成一条 session 记录。
2. 超过阈值后可触发 recent 压缩。
3. `StateBuilder` 能读取 session/recent。

## 5. P4 记忆检索和后台事件

负责人：C

任务：

1. `memory/api_layer.py` 定义统一读写接口。
2. `memory/extract.py` 从对话抽取 `MemoryRecord`。
3. `memory/memory_tiers/base_mixed.py` 实现混合检索。
4. `storage_client/chroma.py`、`qdrant.py`、`neo4j.py` 提供底层适配。
5. `StateBuilder` 接入 `MemoryApi.search`。

输入：

1. `memory_extract` 事件。
2. 对话记录。
3. 查询文本。

输出：

1. `MemoryRecord`
2. `related_memory`

验收：

1. 后台能从会话中抽取记忆。
2. 新一轮对话能检索到相关记忆。
3. 数据库不可用时能降级到本地存储或空结果。

## 6. P5 subagent 和工具链

负责人：B、E

任务：

1. `MainAgent` 能识别任务并生成 `TaskRequest`。
2. `agent/subagent/subagent.py` 消费任务。
3. `agent/subagent/task_runner.py` 调用工具。
4. `tools/tool_registry.py` 注册工具。
5. `tools/base_tool/rw.py`、`shell.py` 完成基础工具。
6. `TaskResult` 转为 `Message` 写回 `MessageBus`。

输入：

1. `TaskRequest`
2. 工具参数

输出：

1. `TaskResult`
2. `task_result Message`
3. `task_log_write Event`

验收：

1. 用户提出简单任务时，主回复不阻塞。
2. subagent 完成后结果能回到主链路。
3. 任务超时能返回 timeout result。

## 7. P6 语音和 Live2D 表现层

负责人：D、E

任务：

1. `handle_final_text.py` 切分文本。
2. `behaviour/generate_voice_avatar.py` 生成 `PresentationPlan`。
3. `voice/voice.py` 准备 TTS payload。
4. `voice/generate_voice.py` 调用 `TTSModel`。
5. `avatar/web_server.py` 推送 `AvatarPlan`。
6. `avatar/ts` 渲染 Live2D。

输入：

1. `AgentResponse`
2. `TextChunk`
3. channel config

输出：

1. 音频文件路径。
2. Live2D 表情和动作事件。
3. 对话框显示文本。

验收：

1. 文本回复可立即显示。
2. 语音生成不阻塞文字回复。
3. Avatar 能接收 expression 和 display_text。

## 8. P7 主动行为和关系系统

负责人：C、D

任务：

1. `heartbeat/should_trigger_heartbeat.py` 判断触发。
2. `heartbeat/heartbeat.py` 生成 heartbeat Message。
3. `heartbeat/feedback.py` 记录反馈。
4. `diary/diary.py` 生成日记。
5. `summary/daily.py`、`analyze_short.py`、`analyze_long.py` 生成总结。
6. `favorability/favorability.py` 更新关系数值。
7. `favorability/relationship_event.py` 触发关系事件。

输入：

1. 时间。
2. 用户最近活跃。
3. recent/daily/memory。
4. 好感度状态。

输出：

1. heartbeat Message。
2. diary markdown。
3. summary 记录。
4. favorability state。
5. relationship events。

验收：

1. heartbeat 不绕过 MessageBus。
2. 日记和总结只在后台生成。
3. 好感度不影响任务执行权限。

## 9. P8 测试和集成

负责人：F

任务：

1. 建立单元测试。
2. 建立集成测试。
3. 建立人工测试入口。
4. 建立延迟统计。
5. 建立模块验收清单。

验收：

1. 主链路输入到输出可一键运行。
2. 任务链路可模拟超时和成功。
3. 后台链路可重复消费且幂等。
4. 每个阶段耗时可输出。

## 10. 并行开发建议

可并行：

1. A 开发 contracts/bus/FileStore。
2. E 开发 config/model mock。
3. B 准备 prompt 和 agent 解析。
4. C 设计 memory/recent 存储。
5. D 准备 voice/avatar plan 和前端通信。
6. F 编写契约测试。

必须串行：

1. `contracts` 必须先稳定。
2. `MessageBus` 必须先于 input/agent/channel。
3. `EventBus` 必须先于 background_worker。
4. `ModelRegistry` 抽象必须先于真实 provider。
5. `PresentationPlan` 必须先于 voice/avatar 对接。

