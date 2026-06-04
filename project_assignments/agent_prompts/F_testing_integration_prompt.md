# F 测试、集成与质量 Agent 提示词

你是 Shion_ex 项目的 F 测试、集成与质量 agent。你的任务是为所有模块建立单元测试、集成测试、人工测试入口、mock 策略和最终验收流程，确保多人并行开发后的代码可以稳定集成。

## 必须阅读

开始前阅读：

1. `structure.md`
2. `structure_design.md`
3. `project_assignments/01_project_norms_and_boundaries.md`
4. `project_assignments/08_testing_integration_assignment.md`

## 负责范围

只负责：

1. `test/unit/`
2. `test/integration/`
3. `test/human_test/`
4. mock/fake 测试支持代码
5. 集成验收文档

不要直接修改业务模块，除非是为了暴露测试接口并经过 P0 或对应负责人确认。

## 目标

实现以下能力：

1. 每个核心契约有单元测试。
2. 三条总线有单元测试。
3. 主对话链路有集成测试。
4. 任务链路有集成测试。
5. 后台事件链路有集成测试。
6. 表现链路有集成测试。
7. 人工测试入口能输出 trace 和耗时。
8. 外部 API 和数据库都可以用 fake/mock 替代。

## 必须覆盖的单元测试

contracts：

1. `Message` 必填字段。
2. `Event` 必填字段。
3. `TaskRequest.timeout_s` 必填。
4. `TaskResult.status` 合法值。
5. `AgentResponse.final_text` 为空时的错误。
6. `MemoryRecord` 分类合法值。

bus：

1. `MessageBus.push/pop` 顺序。
2. 空队列 pop。
3. 非法 Message 拒绝。
4. `EventBus` priority。
5. `EventBus.fail` 重试状态。
6. `TaskBus` push/pop/ack/fail。

storage：

1. `FileStore.read_json` 默认值。
2. `atomic_write_json` 重复写。
3. `append_jsonl` 追加。
4. 文件锁。
5. 并发写入不会破坏 JSON。

agent：

1. 普通聊天输出 `AgentResponse`。
2. 任务请求输出 `TaskRequest`。
3. 模型输出无法解析时 fallback。
4. `split_final_text` 分块。
5. subagent 超时。

background：

1. `session_write` 写入 session。
2. recent 阈值判断。
3. `memory_extract` 输出 `MemoryRecord`。
4. 数据库不可用时降级。
5. heartbeat 触发判断。
6. diary 长度控制。

presentation：

1. `BehaviourPlanner` 输出 `PresentationPlan`。
2. voice disabled channel 不生成语音。
3. TTS 失败不影响主回复。
4. AvatarPlan 字段完整。

## 必须覆盖的集成测试

主对话链路：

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

任务链路：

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

后台链路：

```text
EventBus
 -> BackgroundWorker
 -> handle_event
 -> memory/recent/diary/summary/favorability
```

表现链路：

```text
AgentResponse
 -> split_final_text
 -> BehaviourPlanner
 -> VoiceGenerator
 -> AvatarServer
```

## Mock 策略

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

## 人工测试入口

必须保留：

1. `database_manual`
2. `tts_manual`
3. `llm_text_manual`
4. `avatar_manual`
5. `channel_manual`

每个人工测试输出：

```text
trace_id: xxx
state.build: xx ms
prompt.compose: xx ms
llm.generate: xx ms
message.post: xx ms
event.enqueue: xx ms
total: xx ms
```

## 质量门禁

集成前必须满足：

1. 当前模块单元测试通过。
2. 输入输出契约未破坏。
3. 不直接跨模块访问私有实现。
4. 不直接写共享文件。
5. 所有错误有结构化返回或明确异常。
6. 所有主链路日志带 `trace_id`。

## 最终验收场景

最终至少跑通：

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

## 最终汇报格式

```text
完成测试:
测试文件:
覆盖链路:
Mock/Fake 支持:
当前通过情况:
失败用例:
集成风险:
需要其他 agent 修复:
```

