完成模块:

CLI input、voice input、QQ channel mock adapter
BehaviourPlanner、fake/nonblocking VoiceGenerator、AvatarServer mock
UI 配置安全读写服务与静态配置页
D 模块专项单元测试与人工测试入口
修改文件:

E:\galgame\myai\Shion_ex\input\...
E:\galgame\myai\Shion_ex\channel\...
E:\galgame\myai\Shion_ex\behaviour\...
E:\galgame\myai\Shion_ex\voice\...
E:\galgame\myai\Shion_ex\avatar\...
E:\galgame\myai\Shion_ex\ui\...
E:\galgame\myai\Shion_ex\test\unit\test_io_presentation.py
E:\galgame\myai\Shion_ex\test\human_test\io_presentation_manual.py
输入链路说明:

read_text() 读取 CLI 文本。
build_user_message() / push_user_text() 将文本转为 Message 并写入 MessageBus。
VoiceCollector 支持 mock 音频采集与派发判断。
VoiceInputHandler 支持 mock 转写，并输出 voice Message。
QQChannel 支持 mock poll() 外部消息和 send() 回复记录。
表现链路说明:

BehaviourPlanner.build_plan() 将 AgentResponse + TextChunk 转为完整 PresentationPlan。
VoiceGenerator.generate() 默认生成 fake wav；TTS 单片段失败会记录 last_errors，不抛出阻塞文字链路。
AvatarServer.post_avatar_plan() 将 AvatarPlan 写入 mock 前端事件队列。
UI 配置项:

支持 llm / llm_provider、tts、avatar、channel / channels、heartbeat、storage。
API key/token/secret/password 会脱敏显示。
修改先校验，再用 FileStore.atomic_write_json() 写入。
修改后推送 config_updated Event，不直接重启 worker。
已完成测试:

python -m unittest discover -s test/unit -p test_io_presentation.py 通过，7 tests。
python test/human_test/io_presentation_manual.py 通过，跑通 CLI、voice、QQ、plan、voice、avatar mock 链路。
全量 python -m unittest discover -s test/unit 未通过，失败点在非 D 范围的 config/config.py 创建 config/config.json 时 Windows os.replace 权限错误。
未完成/风险:

QQ、麦克风采集、真实 TTS、真实 Live2D websocket/HTTP 仍是 mock 骨架。
当前 runtime 只调用 planner.plan(response)，我做了兼容默认值；更完整对接应由 runtime 传入 channel_id 和切分后的 TextChunk。
需要其他 agent 对接:

A runtime：把 MessageBus 输入入口、BehaviourPlanner.build_plan(response, chunks, channel_id) 接入主链路。
E model/config：提供真实 TTS provider 的 synthesize(text, voice_config)。
前端/Avatar：接真实 Live2D 前端通信协议。