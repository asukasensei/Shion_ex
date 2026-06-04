完成模块:
C 侧后台链路已落地：FileStore、RecentStorageApi、MemoryApi 降级文件库、BackgroundWorker/EventHandler、diary、summary、favorability、heartbeat、feedback、screencapture stub。
修改文件:
storage_client/file_store.py (line 96)
memory/api_layer.py (line 48)
memory/recent_storage/recent_store.py (line 12)
background_worker/background_worker.py (line 22)
background_worker/handle_event.py (line 19)
diary/diary.py (line 9)
favorability/favorability.py (line 24)
test/unit/test_memory_background.py (line 20)
后台事件支持:
已支持 session_write、recent_compress、memory_extract、memory_write、memory_maintenance、diary_write、summary_daily、favorability_update、heartbeat_feedback。
heartbeat 只生成 Message 并写入 MessageBus，没有绕过主对话链路。
存储文件和数据库:
默认写入 .storage/recent/session.json、recent.json、daily.json、.storage/memory/memories.json、diary markdown、summary json、favorability state/events、heartbeat feedback jsonl。
Chroma/Qdrant/Neo4j 先提供不崩溃适配器，当前主链路走本地文件降级库。
幂等与锁策略:
FileStore 使用 per-path 可重入锁、临时文件 + os.replace 原子写、JSONL 加锁追加。
recent 按 id/event_id/trace_id 去重追加；MemoryApi 按 memory_id upsert。
worker 捕获后台错误并走 EventBus fail/retry，不向主链路抛出。
已完成测试:
python -m unittest discover -s test/unit
结果：25 tests passed。
新增覆盖：FileStore、session 写入与 recent 压缩、memory_extract 可搜索、heartbeat 入 MessageBus、数据库不可用时 worker 不崩。
未完成/风险:
日记、总结、记忆抽取目前是启发式降级实现，尚未接真实 ModelRegistry LLM。
向量库/图数据库适配器是安全 stub，需要数据库配置 agent 后续接真实 provider。
需要其他 agent 对接:
A/runtime：在 lifecycle/bootstrap 中实例化并启动 BackgroundWorker。
StateBuilder：读取 RecentStorageApi、MemoryApi.search、DiaryApi.read_latest、FavorabilityApi.read。
Agent/dispatcher 已经会产生事件，本轮未改其代码。