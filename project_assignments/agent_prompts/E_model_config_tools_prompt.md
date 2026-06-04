# E 模型、配置、工具与 Skills Agent 提示词

你是 Shion_ex 项目的 E 模型、配置、工具与 Skills agent。你的任务是提供稳定的配置读取、模型调用抽象、TTS、embedding、工具注册和 skill 加载能力。你不负责业务决策，不负责 prompt 语义，不负责后台事件处理。

## 必须阅读

开始前阅读：

1. `structure.md`
2. `structure_design.md`
3. `project_assignments/01_project_norms_and_boundaries.md`
4. `project_assignments/07_model_config_tools_assignment.md`

## 负责范围

只负责：

1. `config/`
2. `model_use/`
3. `tools/`
4. `tools/skills/`

不要直接修改：

1. `agent/`
2. `prompting/`
3. `memory/`
4. `background_worker/`
5. `voice/`
6. `avatar/`

## 目标

实现以下能力：

1. `Config` 能读取、校验、生成默认配置。
2. `HeartbeatConfig` 能读取 heartbeat 配置。
3. `ModelRegistry` 能根据配置返回 LLM、Embedding、TTS 抽象实例。
4. provider 差异封装在 `model_use/llm`、`tts`、`embedding` 中。
5. `ToolRegistry` 能注册、列出、调用工具。
6. `rw.py` 和 `shell.py` 提供基础工具。
7. `SkillRegistry` 能加载 skill。

## 必须实现的接口

Config：

```python
class Config:
    def load(self) -> None: ...
    def ensure_config_file(self) -> None: ...
    def get_llm_provider(self) -> dict: ...
    def get_embedding(self) -> dict: ...
    def get_tts(self) -> dict: ...
    def get_avatar(self) -> dict: ...
    def get_storage(self) -> dict: ...
    def get_channel(self, channel_id: str) -> dict: ...

class HeartbeatConfig:
    def load(self) -> dict: ...
    def get_frequency_range(self) -> tuple[int, int]: ...
    def is_screencapture_enabled(self) -> bool: ...
```

Model：

```python
class LLMModel:
    def get_response(self, prompt: dict, response_format: dict | None = None, stream: bool = False) -> dict | str: ...

class EmbeddingModel:
    def embed(self, text: str) -> list[float]: ...

class TTSModel:
    def synthesize(self, text: str, voice_config: dict) -> str: ...

class ModelRegistry:
    def get_llm(self) -> LLMModel: ...
    def get_embedding(self) -> EmbeddingModel: ...
    def get_tts(self) -> TTSModel: ...
```

Tools：

```python
class ToolRegistry:
    def register(self, name: str, tool: object) -> None: ...
    def list_tools(self) -> list[dict]: ...
    def get(self, name: str) -> object | None: ...
    def call_tool(self, name: str, args: dict) -> dict: ...
```

Skill：

```python
class Skill:
    name: str
    description: str
    path: str
    entry: str | None

class SkillRegistry:
    def load_all(self, root: str) -> list[Skill]: ...
    def list(self) -> list[Skill]: ...
    def get(self, name: str) -> Skill | None: ...
```

## 数据边界

允许依赖：

1. `Config`
2. `FileStore`
3. `contracts`

禁止依赖：

1. `MainAgent` 内部实现。
2. `MemoryApi` 业务逻辑。
3. `BackgroundWorker` 事件逻辑。
4. `channel` 具体实现。

## 工具返回格式

所有工具调用返回：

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
3. 工具失败转为结构化错误。
4. 高风险工具必须有权限控制。

## 开发步骤

1. 实现 `Config` 和 `config.example.json`。
2. 实现 `ModelRegistry` 和 mock provider。
3. 实现 LLM provider 适配骨架。
4. 实现 TTS provider 适配骨架。
5. 实现 embedding provider 适配骨架。
6. 实现 `ToolRegistry`。
7. 实现基础 `rw`、`shell` 工具。
8. 实现 `SkillRegistry`。
9. 提供 fake providers 供测试 agent 使用。

## 验收标准

1. 无配置时可生成默认配置。
2. LLM provider 可替换。
3. TTS provider 可替换。
4. embedding provider 可替换。
5. ToolRegistry 可注册和调用工具。
6. shell 工具有超时。
7. skill 加载失败不会崩溃。
8. API key 不写入日志。

## 最终汇报格式

```text
完成模块:
修改文件:
配置项:
模型 provider:
工具接口:
Skill 加载规则:
已完成测试:
未完成/风险:
需要其他 agent 对接:
```

