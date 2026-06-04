# D 输入、渠道、表现与 UI 负责人任务书

负责范围：

1. `input/`
2. `channel/`
3. `behaviour/`
4. `voice/`
5. `avatar/`
6. `ui/`

目标：实现用户输入、外部渠道接入、语音输入、语音输出、Live2D 表现和用户配置界面。该负责人不处理 agent 决策、不写记忆。

## 1. 必须完成的文件

| 文件 | 职责 |
| --- | --- |
| `input/input.py` | CLI 文本输入 |
| `input/voice_input/collect.py` | 语音采集 |
| `input/voice_input/handle_voice.py` | 语音转文字并生成 Message |
| `channel/base.py` | 渠道基类 |
| `channel/qq.py` | QQ 渠道适配 |
| `behaviour/generate_voice_avatar.py` | 表现计划生成 |
| `voice/voice.py` | TTS 前处理 |
| `voice/generate_voice.py` | 语音生成和播放 |
| `avatar/web_server.py` | 后端到 Live2D 前端通信 |
| `avatar/ts/` | Live2D 渲染、透明窗口、对话框 |
| `ui/` | 用户配置界面 |

## 2. 数据边界

### 输入侧

输入模块只能输出 `Message`：

```text
input/channel/voice_input -> Message -> MessageBus
```

禁止：

1. 输入模块直接调用 `MainAgent`。
2. 输入模块直接写 memory。
3. channel 直接调用模型。

### 表现侧

表现模块只能消费 `AgentResponse`、`TextChunk`、`PresentationPlan`：

```text
AgentResponse
 -> handle_final_text
 -> BehaviourPlanner
 -> VoiceGenerator/AvatarServer
```

禁止：

1. 表现层写 memory。
2. 表现层生成后台事件。
3. 语音生成阻塞文字发送。

## 3. Input 输出接口

```python
def read_text() -> str
def build_user_message(text: str, user_id: str, channel_id: str = "cli") -> Message
```

输入：键盘文本。

输出：`Message`。

连接：

```text
input.py -> message_factory.from_user_text -> MessageBus.push
```

## 4. Voice Input 输出接口

```python
class VoiceCollector:
    def start(self) -> None
    def stop(self) -> None
    def collect_once(self) -> bytes | None
    def should_dispatch(self, audio: bytes) -> bool

class VoiceInputHandler:
    def transcribe(self, audio: bytes | str) -> str
    def to_message(self, text: str, media: list[MediaItem], user_id: str, channel_id: str) -> Message
```

输出：`Message`

连接：

```text
VoiceCollector -> VoiceInputHandler -> MessageBus.push
```

## 5. Channel 输出接口

```python
class ChannelAdapter:
    channel_id: str
    def start(self) -> None
    def stop(self) -> None
    def poll(self) -> list[Message]
    def send(self, user_id: str, text: str, meta: dict | None = None) -> None
```

QQ 实现：

```python
class QQChannel(ChannelAdapter):
    def poll(self) -> list[Message]
    def send(self, user_id: str, text: str, meta: dict | None = None) -> None
```

连接：

```text
QQChannel.poll -> MessageBus.push
MessagePoster -> QQChannel.send
```

## 6. Behaviour 输出接口

```python
class BehaviourPlanner:
    def build_plan(self, response: AgentResponse, chunks: list[TextChunk], channel_id: str) -> PresentationPlan
    def should_generate_voice(self, channel_id: str, response: AgentResponse) -> bool
    def should_update_avatar(self, channel_id: str, response: AgentResponse) -> bool
```

输出：`PresentationPlan`

要求：

1. 根据 channel 判断是否生成语音。
2. 根据 `emotion_hint` 选择表情。
3. 输出必须带 `trace_id`。
4. voice/avatar 可以异步执行。

## 7. Voice 输出接口

```python
class Voice:
    def merge_short_chunks(self, chunks: list[TextChunk]) -> list[TextChunk]
    def prepare_tts_payload(self, chunk: TextChunk, config: dict) -> dict

class VoiceGenerator:
    def generate(self, plan: VoicePlan) -> list[str]
    def play(self, audio_paths: list[str]) -> None
```

输入：`VoicePlan`

输出：

1. 音频文件路径。
2. 播放动作。

要求：

1. 小片段合并。
2. 音频缓存到 `voice/output/`。
3. 生成失败不影响文字回复。

## 8. Avatar 输出接口

```python
class AvatarServer:
    def start(self) -> None
    def stop(self) -> None
    def post_avatar_plan(self, plan: AvatarPlan) -> None
```

输入：`AvatarPlan`

输出：前端事件。

前端要求：

1. 渲染 Live2D。
2. 支持 expression。
3. 支持 motion。
4. 支持 display_text。
5. 支持隐藏对话框。
6. 支持透明窗口。

## 9. UI 职责

UI 可修改：

1. LLM 配置。
2. TTS 配置。
3. Avatar 配置。
4. Channel 配置。
5. Heartbeat 配置。
6. Storage 配置。

输出：

1. 更新后的配置。
2. `config_updated Event`。

规则：

1. API key 脱敏显示。
2. 配置修改先校验，再写入。
3. UI 不直接重启 worker。

## 10. 与其他人员的接口

| 对接对象 | 需要对方提供 | 提供给对方 |
| --- | --- | --- |
| A 核心运行时 | `MessageBus`、`MessagePoster`、`PresentationPlan` 契约 | `ChannelAdapter`、输入 Message |
| B Agent | `AgentResponse`、`TextChunk`、`emotion_hint` | 表现计划消费反馈 |
| C 记忆后台 | heartbeat 关系事件和配置 | 用户反馈入口 |
| E 模型配置 | `TTSModel`、avatar config | TTS payload 需求 |
| F 测试 | mock Message/AgentResponse | 人工测试入口 |

## 11. 验收清单

1. CLI 输入能进入 MessageBus。
2. voice 输入能转成 Message。
3. QQ 渠道能 poll 和 send。
4. `BehaviourPlanner` 能输出完整 `PresentationPlan`。
5. TTS 失败不影响文字输出。
6. Avatar server 可收到 plan。
7. UI 修改配置不破坏 config 文件。

