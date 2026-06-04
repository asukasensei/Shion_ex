完成模块:
已完成 A runtime 对接：真实 MainAgent、SubAgent、TaskRunner、BackgroundWorker、ModelRegistry(config)、BehaviourPlanner、StateBuilder 都已接入。
新增 TaskWorker，负责消费 TaskBus，调用 SubAgent，把 TaskResult 回流 MessageBus，并投递 task_log_write 事件。
修改文件:
runtime/bootstrap.py
runtime/dispatcher.py
runtime/app_context.py
runtime/lifecycle.py
runtime/task_worker.py
state/state_builder.py
main.py
loop.py
新增/更新 runtime 集成单测。
对外接口:
bootstrap_app() 现在会组装真实 runtime 依赖。
start_task_worker(context) 已加入 lifecycle。
StateBuilder.build(message) 会读取 recent、memory、diary、favorability。
dispatcher 会调用 BehaviourPlanner.build_plan(response, chunks, channel_id)。
依赖的其他负责人:
B: MainAgent/SubAgent/TaskRunner
C: BackgroundWorker 和各 storage API
D: input、BehaviourPlanner
E: ModelRegistry(config)、tools
已完成测试:
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s test/unit
结果：36 tests OK
未完成/风险:
task_log_write 事件已由 TaskWorker 投递，但当前 EventHandler 未实际消费该类型，会安全返回未处理。
lifecycle 会启动后台线程；测试中已验证可 shutdown。
需要 P0 确认的问题:
是否要把 task_log_write 正式加入 C 侧 EventHandler 消费表。