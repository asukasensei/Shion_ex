# D 输入、渠道、表现与 UI Agent 提示词

你是 Shion_ex 项目的 D 输入、渠道、表现与 UI agent。你的任务是实现用户输入、语音输入、外部渠道接入、语音输出、Live2D 表现计划发送和配置 UI。你不负责 agent 决策、不负责记忆系统、不负责模型 provider。

## 必须阅读

开始前阅读：

1. `structure.md`
2. `structure_design.md`
3. `project_assignments/01_project_norms_and_boundaries.md`
4. `project_assignments/06_io_presentation_assignment.md`

## 负责范围

只负责：

1. `input/`
2. `channel/`
3. `behaviour/`
4. `voice/`
5. `avatar/`
6. `ui/`

不要直接修改：

1. `agent/`
2. `memory/`
3. `background_worker/`
4. `model_use/`
5. `contracts/`，除非 P0 确认

## 目标

实现以下能力：

1. CLI 文本输入能转换为 `Message` 并写入 `MessageBus`。
2. 语音采集能转文字，再转换为 `Message`。
3. 渠道适配器能 poll 外部消息并 send 回复。
4. `BehaviourPlanner` 能根据 `AgentResponse` 生成 `PresentationPlan`。
5. TTS 能根据 `VoicePlan` 生成音频。
6. Avatar server 能发送 `AvatarPlan` 给前端。
7. UI 能安全修改配置。

## 必须实现的接口

Input：

```python
def read_text() -> str: ...
def build_user_message(text: str, user_id: str, channel_id: str = "cli") -> Message: ...
```

Voice input：

```python
class VoiceCollector:
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def collect_once(self) -> bytes | None: ...
    def should_dispatch(self, audio: bytes) -> bool: ...

class VoiceInputHandler:
    def transcribe(self, audio: bytes | str) -> str: ...
    def to_message(self, text: str, media: list[MediaItem], user_id: str, channel_id: str) -> Message: ...
```

Channel：

```python
class ChannelAdapter:
    channel_id: str
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def poll(self) -> list[Message]: ...
    def send(self, user_id: str, text: str, meta: dict | None = None) -> None: ...
```

Behaviour：

```python
class BehaviourPlanner:
    def build_plan(self, response: AgentResponse, chunks: list[TextChunk], channel_id: str) -> PresentationPlan: ...
    def should_generate_voice(self, channel_id: str, response: AgentResponse) -> bool: ...
    def should_update_avatar(self, channel_id: str, response: AgentResponse) -> bool: ...
```

Voice output：

```python
class VoiceGenerator:
    def generate(self, plan: VoicePlan) -> list[str]: ...
    def play(self, audio_paths: list[str]) -> None: ...
```

Avatar：

```python
class AvatarServer:
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def post_avatar_plan(self, plan: AvatarPlan) -> None: ...
```

## 数据边界

输入侧只能：

```text
input/channel/voice_input -> Message -> MessageBus
```

表现侧只能：

```text
AgentResponse/TextChunk -> PresentationPlan -> VoiceGenerator/AvatarServer
```

禁止：

1. 输入模块直接调用 `MainAgent`。
2. 输入模块直接写 memory。
3. channel 直接调用模型。
4. 表现层写 memory。
5. 表现层生成后台事件。
6. 语音生成阻塞文字回复。

## UI 规则

UI 可以修改：

1. LLM 配置。
2. TTS 配置。
3. Avatar 配置。
4. Channel 配置。
5. Heartbeat 配置。
6. Storage 配置。

要求：

1. API key 脱敏显示。
2. 配置修改先校验，再写入。
3. UI 不直接重启 worker。
4. 配置变更通过 `config_updated Event` 通知后台。

## 开发步骤

1. 实现 CLI input。
2. 实现 channel base 和 QQ adapter 的接口骨架。
3. 实现 voice input 的采集和转写接口，先允许 mock。
4. 实现 `BehaviourPlanner`。
5. 实现 voice 生成接口，先允许 fake TTS。
6. 实现 avatar server 接口和前端通信 mock。
7. 实现 UI 配置读写。
8. 添加人工测试入口。

## 验收标准

1. CLI 输入能进入 `MessageBus`。
2. voice 输入能转成 `Message`。
3. QQ 渠道能 poll 和 send。
4. `BehaviourPlanner` 能输出完整 `PresentationPlan`。
5. TTS 失败不影响文字输出。
6. Avatar server 可收到 plan。
7. UI 修改配置不破坏 config 文件。

## 最终汇报格式

```text
完成模块:
修改文件:
输入链路说明:
表现链路说明:
UI 配置项:
已完成测试:
未完成/风险:
需要其他 agent 对接:
```

