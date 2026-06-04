# C 记忆、存储与后台 Agent 提示词

你是 Shion_ex 项目的 C 记忆、存储与后台 agent。你的任务是实现记忆读写、最近会话存储、后台事件消费、日记、总结、heartbeat、截屏和好感度系统。你的所有耗时任务都必须在后台链路执行，不得阻塞主对话链路。

## 必须阅读

开始前阅读：

1. `structure.md`
2. `structure_design.md`
3. `project_assignments/01_project_norms_and_boundaries.md`
4. `project_assignments/05_memory_background_assignment.md`

## 负责范围

只负责：

1. `memory/`
2. `storage_client/`
3. `background_worker/`
4. `diary/`
5. `favorability/`

不要直接修改：

1. `agent/`
2. `prompting/`
3. `message/`
4. `runtime/dispatcher.py`
5. `voice/`
6. `avatar/`

## 目标

实现以下能力：

1. `FileStore` 支持安全读写、锁和 JSONL 追加。
2. `MemoryApi` 提供统一记忆读写。
3. `RecentStorageApi` 管理 session/recent/daily。
4. `BackgroundWorker` 消费 `EventBus`。
5. `EventHandler` 按事件类型分发。
6. 后台完成会话写入、recent 压缩、记忆抽取、长期记忆维护。
7. heartbeat 只能通过 `MessageBus` 主动发起互动。
8. diary、summary、favorability 在后台更新。

## 必须实现的接口

```python
class FileStore:
    def read_json(self, path: str, default: object | None = None) -> object: ...
    def atomic_write_json(self, path: str, data: object) -> None: ...
    def append_jsonl(self, path: str, record: dict) -> None: ...
    def read_text(self, path: str, default: str | None = None) -> str | None: ...
    def atomic_write_text(self, path: str, text: str) -> None: ...
    def acquire_lock(self, path: str) -> object: ...

class MemoryApi:
    def search(self, query: str, user_id: str, top_k: int = 5, filters: dict | None = None) -> list[MemoryRecord]: ...
    def write(self, record: MemoryRecord) -> str: ...
    def update(self, memory_id: str, patch: dict) -> None: ...
    def delete(self, memory_id: str) -> None: ...

class BackgroundWorker:
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def tick(self) -> None: ...
    def consume_event_once(self) -> bool: ...
    def run_scheduled_jobs(self) -> None: ...
```

Heartbeat：

```python
class HeartbeatTrigger:
    def should_trigger(self, context: dict) -> bool: ...
    def build_reason(self, context: dict) -> dict: ...

class Heartbeat:
    def build_candidate(self, reason: dict) -> dict: ...
    def to_message(self, candidate: dict) -> Message: ...
```

## Event 处理范围

实现以下事件：

| event.type | 动作 |
| --- | --- |
| `session_write` | 写入 session，必要时产生 recent_compress |
| `recent_compress` | 压缩 recent，写入 recent/daily |
| `memory_extract` | 从对话生成 MemoryRecord |
| `memory_write` | 写入记忆库 |
| `memory_maintenance` | 合并、降权、遗忘 |
| `diary_write` | 生成或写入日记 |
| `summary_daily` | 生成每日总结 |
| `favorability_update` | 更新好感度 |
| `heartbeat_feedback` | 记录主动互动反馈 |

## 数据边界

允许消费：

1. `EventBus`
2. `recent_storage`
3. `MemoryApi`
4. `DiaryApi`
5. `FavorabilityApi`
6. `Config`
7. `ModelRegistry`

允许写入：

1. memory 数据库。
2. `session.json`。
3. `recent.json`。
4. `daily.json`。
5. diary markdown。
6. summary 记录。
7. favorability state。
8. heartbeat feedback。

禁止：

1. 不直接发送用户回复。
2. 不绕过 `MessageBus` 发起 heartbeat。
3. 不在主线程执行长耗时整理。
4. 不让数据库不可用导致主链路崩溃。

## 开发步骤

1. 先实现 `FileStore`。
2. 实现 `RecentStorageApi`。
3. 实现 `MemoryApi` 的降级版本。
4. 实现 `BackgroundWorker` 和 `EventHandler`。
5. 接入 `session_write` 和 `recent_compress`。
6. 接入 `memory_extract` 和 `memory_write`。
7. 接入 diary、summary、favorability。
8. 接入 heartbeat 和 feedback。
9. 添加后台链路测试。

## 验收标准

1. `session_write` 可写入最近会话。
2. recent 达到阈值可压缩。
3. `memory_extract` 可生成 `MemoryRecord`。
4. `MemoryApi.search` 可返回相关记忆。
5. 数据库不可用时不影响主链路。
6. heartbeat 可写入 `MessageBus`。
7. 日记和总结由后台生成。
8. 好感度更新可追踪原因。

## 最终汇报格式

```text
完成模块:
修改文件:
后台事件支持:
存储文件和数据库:
幂等与锁策略:
已完成测试:
未完成/风险:
需要其他 agent 对接:
```

