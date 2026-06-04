此文件为项目规范，所有修改应该遵循本文档规则
本文档对所有开发者和 agent 生效。任何模块开发前必须先阅读本文件，再阅读自己的任务书。

## 1. 总体架构边界

系统分为三条主链路：

```text
实时消息链路:
input/channel/voice/heartbeat/subagent
 -> Message
 -> MessageBus
 -> MessageDispatcher
 -> StateBuilder
 -> PromptComposer
 -> MainAgent
 -> MessagePoster/BehaviourPlanner

后台事件链路:
mainagent/runtime/background
 -> Event
 -> EventBus
 -> BackgroundWorker
 -> memory/recent/diary/summary/favorability

长任务链路:
MainAgent
 -> TaskRequest
 -> TaskBus
 -> SubAgent
 -> TaskResult
 -> MessageBus
```

任何模块不得绕开上述链路直接调用其他模块内部实现。

## 2. 数据契约边界

所有跨模块传输必须使用以下契约：

| 契约 | 定义文件 | 用途 |
| --- | --- | --- |
| `Message` | `contracts/message.py` | 实时消息 |
| `Event` | `contracts/event.py` | 后台事件 |
| `TaskRequest` / `TaskResult` | `contracts/task.py` | 长任务 |
| `MessageState` | `contracts/state.py` | 对话上下文快照 |
| `AgentResponse` | `contracts/response.py` | 主 agent 输出 |
| `PresentationPlan` | `contracts/presentation.py` | 语音和 Live2D 表现计划 |
| `MemoryRecord` | `contracts/memory.py` | 记忆记录 |

规则：

1. 禁止跨模块传递未定义的临时字典。
2. 临时字典只能在模块内部使用。
3. 所有契约必须带 `trace_id` 或能追溯到 `trace_id`。
4. 对契约字段的新增、删除、改名必须由核心运行时负责人确认。

## 3. 总线接口规范

### 3.1 MessageBus

输入：`Message`

输出：`Message`

允许生产者：

1. `input`
2. `channel`
3. `voice_input`
4. `heartbeat`
5. `subagent`

允许消费者：

1. `MessageDispatcher`

禁止事项：

1. `memory` 不得直接消费 `MessageBus`。
2. `voice/avatar` 不得直接消费 `MessageBus`。
3. 任何模块不得向 `MessageBus` 写入非 `Message` 对象。

### 3.2 EventBus

输入：`Event`

输出：`Event`

允许生产者：

1. `MainAgent`
2. `SubAgent`
3. `MessageDispatcher`
4. `BackgroundWorker`
5. `UI` 配置变更逻辑

允许消费者：

1. `BackgroundWorker`

禁止事项：

1. `EventBus` 不负责用户即时回复。
2. 视听表现事件不走 `EventBus`，除非只是记录日志。
3. `EventBus` 事件必须可重试、可记录、可幂等。

### 3.3 TaskBus

输入：`TaskRequest`

输出：`TaskRequest`

允许生产者：

1. `MainAgent`
2. `Heartbeat` 中明确需要工具执行的任务

允许消费者：

1. `SubAgent`
2. `TaskRunner`

任务结果必须转为 `TaskResult`，再按 `return_policy` 写回 `MessageBus` 或 `EventBus`。

## 4. 模块读写边界

| 模块 | 可以读 | 可以写 | 禁止 |
| --- | --- | --- | --- |
| `contracts` | 无业务依赖 | 契约定义 | 依赖业务模块 |
| `runtime` | config、bus、registry | trace/log | 实现具体业务 |
| `input/channel` | config | MessageBus | 直接调用 agent |
| `state` | recent、memory、diary、favorability | 无 | 写存储、调用 LLM |
| `prompting` | MessageState | prompt dict | 调用模型、写文件 |
| `agent` | prompt、model、bus | EventBus/TaskBus/MessageBus | 直接写 memory/recent |
| `behaviour` | AgentResponse、config | voice/avatar 输出 | 写 memory、发 EventBus |
| `background_worker` | EventBus、config、storage | memory/recent/diary/summary/favorability | 阻塞主回复 |
| `memory` | storage_client | memory storage | 直接发消息给用户 |
| `model_use` | config | 模型结果 | 理解业务语义 |
| `storage_client` | 文件/数据库 | 文件/数据库 | 判断业务含义 |

## 5. 文件修改规范

共享文件包括：

1. `config.json`
2. `session.json`
3. `recent.json`
4. `daily.json`
5. `task.json`
6. diary markdown
7. task log
8. event log

规则：

1. 共享文件必须通过 `FileStore` 写入。
2. JSON 文件必须使用原子写入。
3. 多 worker 写入同一文件时必须加锁。
4. 追加型日志优先使用 JSONL。
5. 记录必须包含唯一 ID 和 `trace_id`。
6. subagent 不得直接修改核心存储文件。
7. 配置修改必须先校验，再替换。

## 6. 输出接口规范

每个模块交付时必须提供：

1. 对外类和函数列表。
2. 输入契约。
3. 输出契约。
4. 错误返回格式。
5. 与总线连接点。
6. 最小测试用例。

示例：

```text
模块: message/message_bus.py
输入: Message
输出: Message | None
总线: 本身为 MessageBus
错误: 非法 Message 抛 ValidationError
测试: push/pop 顺序、空队列、非法消息拒绝
```

## 7. Definition of Done

一个模块完成必须满足：

1. 文件职责与 `structure_design.md` 一致。
2. 只修改自己负责的目录。
3. 输入输出契约明确。
4. 单元测试通过。
5. 至少提供一个集成调用示例。
6. 不阻塞主链路。
7. 所有日志和错误带 `trace_id`。
8. 没有直接跨层调用。

## 8. 跨负责人改动流程

需要修改其他负责人模块时：

1. 先写明修改原因。
2. 标出受影响契约。
3. 通知依赖方。
4. 更新对应任务文档或 `structure_design.md`。
5. 再提交代码修改。

公共契约变更必须优先处理，因为它会影响所有模块。
