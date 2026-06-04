# C 记忆、存储与后台负责人任务书

负责范围：

1. `memory/`
2. `storage_client/`
3. `background_worker/`
4. `diary/`
5. `favorability/`
6. 记忆压缩、日记、总结、heartbeat、关系系统

目标：实现所有后台持久化、记忆检索、会话压缩、自主行为和关系变化逻辑，保证这些任务不阻塞主对话链路。

## 1. 必须完成的文件

| 文件 | 职责 |
| --- | --- |
| `storage_client/file_store.py` | 文件原子读写、锁、JSONL 追加 |
| `storage_client/chroma.py` | Chroma 适配 |
| `storage_client/qdrant.py` | Qdrant 适配 |
| `storage_client/neo4j.py` | Neo4j 适配 |
| `memory/api_layer.py` | 统一 MemoryApi |
| `memory/extract.py` | 记忆抽取 |
| `memory/memory_tiers/base_mixed.py` | 混合检索 |
| `memory/memory_tiers/policy.py` | 分层和遗忘策略 |
| `memory/recent_storage/recent_store.py` | 最近会话存储 |
| `memory/recent_storage/handle_recent.py` | 最近会话业务辅助 |
| `background_worker/background_worker.py` | 后台 worker |
| `background_worker/handle_event.py` | 事件分发 |
| `background_worker/memory_handle/handle_memory.py` | 记忆事件处理 |
| `background_worker/memory_handle/handle_recent.py` | recent 压缩 |
| `background_worker/memory_handle/handle_database_memory.py` | 长期记忆维护 |
| `background_worker/heartbeat/should_trigger_heartbeat.py` | heartbeat 触发判断 |
| `background_worker/heartbeat/heartbeat.py` | heartbeat 消息生成 |
| `background_worker/heartbeat/feedback.py` | heartbeat 反馈记录 |
| `background_worker/screencapture/screencapture.py` | 截屏媒体采集 |
| `background_worker/summary/daily.py` | 日总结 |
| `background_worker/summary/analyze_short.py` | 短期状态分析 |
| `background_worker/summary/analyze_long.py` | 长期状态分析 |
| `diary/diary.py` | 日记读写和生成 |
| `favorability/favorability.py` | 好感度读写和更新 |
| `favorability/relationship_event.py` | 关系事件触发 |

## 2. 数据边界

### 可以消费

1. `EventBus`
2. `recent_storage`
3. `MemoryApi`
4. `DiaryApi`
5. `FavorabilityApi`
6. `Config`
7. `ModelRegistry`

### 可以写入

1. memory 数据库。
2. `session.json`。
3. `recent.json`。
4. `daily.json`。
5. diary markdown。
6. summary 记录。
7. favorability state。
8. heartbeat feedback。

### 禁止

1. 不直接发送用户回复。
2. 不绕过 `MessageBus` 发起 heartbeat。
3. 不在主线程执行长耗时整理。
4. 不让数据库不可用导致主链路崩溃。

## 3. FileStore 输出接口

```python
class FileStore:
    def read_json(self, path: str, default: object | None = None) -> object
    def atomic_write_json(self, path: str, data: object) -> None
    def append_jsonl(self, path: str, record: dict) -> None
    def read_text(self, path: str, default: str | None = None) -> str | None
    def atomic_write_text(self, path: str, text: str) -> None
    def acquire_lock(self, path: str) -> object
```

要求：

1. 写 JSON 必须原子替换。
2. 共享文件写入必须加锁。
3. 写入失败必须抛出明确异常。
4. 不吞错误。

## 4. MemoryApi 输出接口

```python
class MemoryApi:
    def search(self, query: str, user_id: str, top_k: int = 5, filters: dict | None = None) -> list[MemoryRecord]
    def write(self, record: MemoryRecord) -> str
    def update(self, memory_id: str, patch: dict) -> None
    def delete(self, memory_id: str) -> None
```

检索输出给：

1. `StateBuilder`
2. `summary/analyze_long.py`
3. `heartbeat`

写入来源：

1. `memory_extract Event`
2. `memory_write Event`
3. `memory_maintenance Event`

## 5. BackgroundWorker 输出接口

```python
class BackgroundWorker:
    def start(self) -> None
    def stop(self) -> None
    def tick(self) -> None
    def consume_event_once(self) -> bool
    def run_scheduled_jobs(self) -> None
```

`consume_event_once` 处理：

| event.type | 输出 |
| --- | --- |
| `session_write` | session 记录，可能产生 `recent_compress` |
| `recent_compress` | recent/daily 更新 |
| `memory_extract` | `MemoryRecord` |
| `memory_write` | 数据库写入 |
| `memory_maintenance` | 合并、降权、遗忘 |
| `diary_write` | diary markdown |
| `summary_daily` | summary 记录 |
| `favorability_update` | 好感度状态 |
| `heartbeat_feedback` | feedback 记录 |

## 6. Heartbeat 输出接口

```python
class HeartbeatTrigger:
    def should_trigger(self, context: dict) -> bool
    def build_reason(self, context: dict) -> dict

class Heartbeat:
    def build_candidate(self, reason: dict) -> dict
    def to_message(self, candidate: dict) -> Message
```

输出：`Message`

连接：

```text
BackgroundWorker.run_scheduled_jobs
 -> HeartbeatTrigger
 -> Heartbeat.to_message
 -> MessageBus.push
```

要求：

1. heartbeat 只通过 `MessageBus` 进入主链路。
2. heartbeat 需要带 `source="heartbeat"`。
3. heartbeat 需要带触发原因 meta。

## 7. Diary 和 Summary

`DiaryApi`：

```python
class DiaryApi:
    def read_latest(self, user_id: str) -> str | None
    def read_by_date(self, user_id: str, date: str) -> str | None
    def should_create(self, user_id: str, date: str) -> bool
    def create(self, user_id: str, date: str, daily_records: list[dict]) -> str
    def write(self, user_id: str, date: str, text: str) -> None
```

日记要求：

1. 100 到 300 字。
2. 突出关系变化和理解加深。
3. 不写流水账。
4. 由后台定时触发。

Summary 要求：

1. `daily.py` 负责每日总结。
2. `analyze_short.py` 负责短期情绪和需求。
3. `analyze_long.py` 负责长期偏好和关系。

## 8. Favorability

```python
class FavorabilityApi:
    def read(self, user_id: str) -> dict
    def update(self, user_id: str, delta: dict, reason: dict) -> dict
    def calculate_delta(self, dialogue: dict, emotion_hint: dict) -> dict
```

要求：

1. 不影响任务执行权限。
2. 影响语气、表情、主动事件。
3. 每次更新记录原因。
4. 关系事件由 `RelationshipEventDetector` 输出。

## 9. 与其他人员的接口

| 对接对象 | 需要对方提供 | 提供给对方 |
| --- | --- | --- |
| A 核心运行时 | `EventBus`、`MessageBus`、`AppContext` | `BackgroundWorker` |
| B Agent | 对话 payload、emotion_hint | `related_memory`、favorability 状态 |
| D 输入表现 | heartbeat Message 进入 MessageBus | 关系事件和表情建议 |
| E 模型配置 | `LLMModel`、embedding、storage config | 数据库适配需求 |
| F 测试 | 测试事件和 mock storage | 后台链路测试入口 |

## 10. 验收清单

1. `session_write` 可写入最近会话。
2. recent 达到阈值可压缩。
3. `memory_extract` 可生成 `MemoryRecord`。
4. `MemoryApi.search` 可返回相关记忆。
5. 数据库不可用时不影响主链路。
6. heartbeat 可写入 `MessageBus`。
7. 日记和总结由后台生成。
8. 好感度更新可追踪原因。

