# E 模型、配置、工具与 Skills 负责人任务书

负责范围：

1. `config/`
2. `model_use/`
3. `tools/`
4. `tools/skills/`

目标：为其他模块提供稳定的配置读取、模型调用、TTS、embedding、工具注册和 skill 加载能力。该负责人不实现业务决策。

## 1. 必须完成的文件

| 文件 | 职责 |
| --- | --- |
| `config/config.py` | 统一配置读取和校验 |
| `config/config_heartbeat.py` | heartbeat 配置读取 |
| `config/config.example.json` | 配置示例 |
| `config/mainagent.md` | 主 agent 人设提示词 |
| `model_use/model.py` | 模型抽象和 ModelRegistry |
| `model_use/llm/openai.py` | OpenAI LLM provider |
| `model_use/llm/deepseek.py` | DeepSeek LLM provider |
| `model_use/llm/qwen.py` | Qwen LLM provider |
| `model_use/tts/openai.py` | OpenAI TTS provider |
| `model_use/tts/qwen.py` | Qwen TTS provider |
| `model_use/tts/doubao.py` | Doubao TTS provider |
| `model_use/embedding/qwen.py` | Qwen embedding provider |
| `tools/tool_registry.py` | 工具注册和调用 |
| `tools/base_tool/rw.py` | 基础读写工具 |
| `tools/base_tool/shell.py` | 基础命令工具 |
| `tools/skills/skill.py` | Skill 加载和查询 |

## 2. 数据边界

### 可以依赖

1. `Config`
2. `FileStore`
3. `contracts`

### 不可以依赖

1. `MainAgent` 内部实现。
2. `MemoryApi` 业务逻辑。
3. `BackgroundWorker` 事件逻辑。
4. `channel` 具体实现。

## 3. Config 输出接口

```python
class Config:
    def load(self) -> None
    def ensure_config_file(self) -> None
    def get_llm_provider(self) -> dict
    def get_embedding(self) -> dict
    def get_tts(self) -> dict
    def get_avatar(self) -> dict
    def get_storage(self) -> dict
    def get_channel(self, channel_id: str) -> dict
```

输出给：

1. `runtime/bootstrap.py`
2. `ModelRegistry`
3. `VoiceGenerator`
4. `AvatarServer`
5. `ChannelAdapter`
6. `BackgroundWorker`

要求：

1. 不存在配置时从 example 创建。
2. API key 不写入日志。
3. 配置错误必须给出明确字段。
4. 配置变更由 UI 通过 `FileStore` 写入。

## 4. HeartbeatConfig 输出接口

```python
class HeartbeatConfig:
    def load(self) -> dict
    def get_frequency_range(self) -> tuple[int, int]
    def is_screencapture_enabled(self) -> bool
```

输出给：

1. `HeartbeatTrigger`
2. `ScreenCapture`

## 5. ModelRegistry 输出接口

```python
class LLMModel:
    def get_response(self, prompt: dict, response_format: dict | None = None, stream: bool = False) -> dict | str

class EmbeddingModel:
    def embed(self, text: str) -> list[float]

class TTSModel:
    def synthesize(self, text: str, voice_config: dict) -> str

class ModelRegistry:
    def get_llm(self) -> LLMModel
    def get_embedding(self) -> EmbeddingModel
    def get_tts(self) -> TTSModel
```

规则：

1. provider 差异必须封装在 provider 文件内。
2. 业务模块不得直接调用 provider。
3. 模型异常应转为统一错误结构。
4. 流式输出最终必须能汇总为完整结果。

## 6. ToolRegistry 输出接口

```python
class ToolRegistry:
    def register(self, name: str, tool: object) -> None
    def list_tools(self) -> list[dict]
    def get(self, name: str) -> object | None
    def call_tool(self, name: str, args: dict) -> dict
```

工具返回格式：

```json
{
  "success": true,
  "data": {},
  "error": null,
  "meta": {
    "elapsed_ms": 0
  }
}
```

要求：

1. 工具调用记录耗时。
2. 工具调用记录 task_id。
3. 工具失败不抛到主链路，转为结构化错误。
4. 高风险工具必须有权限控制。

## 7. 基础工具职责

### `rw.py`

```python
class ReadWriteTool:
    name = "rw"
    def read(self, path: str) -> str
    def write(self, path: str, content: str) -> dict
```

要求：

1. 路径校验。
2. 写共享数据时走 `FileStore`。
3. 不允许覆盖未授权路径。

### `shell.py`

```python
class ShellTool:
    name = "shell"
    def run(self, command: str, timeout_s: int = 30) -> dict
```

要求：

1. 限制危险命令。
2. 有超时控制。
3. 返回 stdout、stderr、exit_code、elapsed_ms。

## 8. SkillRegistry 输出接口

```python
class Skill:
    name: str
    description: str
    path: str
    entry: str | None

class SkillRegistry:
    def load_all(self, root: str) -> list[Skill]
    def list(self) -> list[Skill]
    def get(self, name: str) -> Skill | None
```

要求：

1. 每个 skill 目录包含 `skill.md`。
2. 加载失败不影响其他 skill。
3. skill 描述用于 subagent 选择工具。

## 9. 与其他人员的接口

| 对接对象 | 需要对方提供 | 提供给对方 |
| --- | --- | --- |
| A 核心运行时 | `AppContext` 初始化需求 | `Config`、`ModelRegistry` |
| B Agent | prompt、response_format | LLM 调用接口、ToolRegistry |
| C 记忆后台 | embedding、storage config | EmbeddingModel、数据库配置 |
| D 表现层 | TTS payload、avatar config | TTSModel、配置读取 |
| F 测试 | mock provider 需求 | mock model 和 fake tools |

## 10. 验收清单

1. 无配置时可生成默认配置。
2. LLM provider 可替换。
3. TTS provider 可替换。
4. embedding provider 可替换。
5. ToolRegistry 可注册和调用工具。
6. shell 工具有超时。
7. skill 加载失败不会崩溃。

