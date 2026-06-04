# F 测试、集成与质量负责人任务书

负责范围：

1. `test/unit/`
2. `test/integration/`
3. `test/human_test/`
4. 端到端链路验收。
5. trace、延迟、失败场景测试。

目标：确保多人并行开发后可以稳定集成，主链路、任务链路和后台链路都有明确验收标准。

## 1. 必须完成的测试目录

| 目录 | 职责 |
| --- | --- |
| `test/unit/` | 单模块测试 |
| `test/integration/` | 跨模块链路测试 |
| `test/human_test/` | 人工测试入口 |

## 2. 单元测试清单

### contracts

必须测试：

1. `Message` 必填字段。
2. `Event` 必填字段。
3. `TaskRequest.timeout_s` 必填。
4. `TaskResult.status` 合法值。
5. `AgentResponse.final_text` 为空时的错误。
6. `MemoryRecord` 分类合法值。

### bus

必须测试：

1. `MessageBus.push/pop` 顺序。
2. 空队列 pop。
3. 非法 Message 拒绝。
4. `EventBus` priority。
5. `EventBus.fail` 重试状态。
6. `TaskBus` push/pop/ack/fail。

### storage

必须测试：

1. `FileStore.read_json` 默认值。
2. `atomic_write_json` 重复写。
3. `append_jsonl` 追加。
4. 文件锁。
5. 并发写入不会破坏 JSON。

### agent

必须测试：

1. 普通聊天输出 `AgentResponse`。
2. 任务请求输出 `TaskRequest`。
3. 模型输出无法解析时 fallback。
4. `split_final_text` 分块。
5. subagent 超时。

### memory/background

必须测试：

1. `session_write` 写入 session。
2. recent 阈值判断。
3. `memory_extract` 输出 `MemoryRecord`。
4. 数据库不可用时降级。
5. heartbeat 触发判断。
6. diary 长度控制。

### presentation

必须测试：

1. `BehaviourPlanner` 输出 `PresentationPlan`。
2. voice disabled channel 不生成语音。
3. TTS 失败不影响主回复。
4. AvatarPlan 字段完整。

## 3. 集成测试清单

### 主对话链路

```text
input text
 -> MessageBus
 -> Dispatcher
 -> StateBuilder
 -> ChatPromptComposer
 -> MainAgent
 -> MessagePoster
 -> EventBus(session_write/memory_extract/favorability_update)
```

验收：

1. 能得到文字回复。
2. 生成 session_write 事件。
3. trace 完整。

### 任务链路

```text
MainAgent
 -> TaskRequest
 -> TaskBus
 -> SubAgent
 -> ToolRegistry
 -> TaskResult
 -> MessageBus
 -> MainAgent.handle_task_result
```

验收：

1. 成功任务能回流。
2. 失败任务能回流。
3. 超时任务能回流。
4. task log 有记录。

### 后台链路

```text
EventBus
 -> BackgroundWorker
 -> handle_event
 -> memory/recent/diary/summary/favorability
```

验收：

1. 事件可消费。
2. 失败可重试。
3. 重复消费幂等。
4. 不阻塞主链路。

### 表现链路

```text
AgentResponse
 -> split_final_text
 -> BehaviourPlanner
 -> VoiceGenerator
 -> AvatarServer
```

验收：

1. PresentationPlan 完整。
2. TTS 可 mock。
3. Avatar 可 mock。

## 4. 人工测试入口

必须保留：

| 入口 | 用途 |
| --- | --- |
| `database_manual` | 输入语句，输出记忆查询结果 |
| `tts_manual` | 输入文本，生成语音并播放 |
| `llm_text_manual` | 禁用 memory/tts/avatar，仅测文字 |
| `avatar_manual` | 输入文本，测试表情计划 |
| `channel_manual` | 渠道消息转 Message 测试 |

每个人工测试必须输出：

```text
trace_id: xxx
state.build: xx ms
prompt.compose: xx ms
llm.generate: xx ms
message.post: xx ms
event.enqueue: xx ms
total: xx ms
```

## 5. Mock 策略

需要提供：

1. `FakeLLMModel`
2. `FakeEmbeddingModel`
3. `FakeTTSModel`
4. `FakeMemoryApi`
5. `FakeRecentStorageApi`
6. `FakeChannel`
7. `FakeAvatarServer`
8. `FakeToolRegistry`

目标：

1. 不依赖外部 API 也能跑测试。
2. 不依赖真实数据库也能跑集成测试。
3. 不依赖真实 Live2D 也能验收表现层接口。

## 6. 性能指标

初期建议目标：

| 阶段 | 目标 |
| --- | --- |
| message enqueue | 小于 10 ms |
| state build 无数据库 | 小于 50 ms |
| prompt compose | 小于 30 ms |
| message post CLI | 小于 20 ms |
| event enqueue | 小于 10 ms |
| background event consume | 不阻塞主链路 |

LLM、TTS、embedding 依赖外部服务，不做固定耗时要求，但必须记录耗时。

## 7. 质量门禁

集成前必须满足：

1. 当前模块单元测试通过。
2. 输入输出契约未破坏。
3. 不直接跨模块访问私有实现。
4. 不直接写共享文件。
5. 所有错误有结构化返回或明确异常。
6. 所有主链路日志带 `trace_id`。

## 8. 与其他人员的接口

| 对接对象 | 需要对方提供 | 提供给对方 |
| --- | --- | --- |
| A 核心运行时 | bus 和 contracts 测试入口 | 契约测试反馈 |
| B Agent | mock model 和 response 示例 | agent 链路测试 |
| C 记忆后台 | mock storage 和事件样例 | 后台幂等测试 |
| D 输入表现 | fake channel/avatar/TTS | 表现链路测试 |
| E 模型工具 | fake providers/tools | provider 替换测试 |

## 9. 最终验收场景

最终至少跑通以下场景：

1. CLI 输入普通聊天，得到回复。
2. CLI 输入明确任务，subagent 完成并回流。
3. 连续多轮对话后 recent 被压缩。
4. 对话触发 memory_extract，并能在下一轮检索。
5. heartbeat 主动生成消息并复用主链路。
6. 日记在后台生成。
7. 好感度更新但不影响任务权限。
8. voice/avatar 接收到表现计划。
9. 配置文件修改后仍可启动。
10. 数据库不可用时主链路不崩溃。

