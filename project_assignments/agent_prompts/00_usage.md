# Agent 提示词使用说明

本目录中的文件是可直接复制给不同开发 agent 的任务提示词。建议每个 agent 只接收自己对应的提示词，避免职责扩散。

## 提示词列表

| 文件 | 对应角色 | 用途 |
| --- | --- | --- |
| `P0_architect_guard_prompt.md` | P0 架构守门 agent | 负责协调、边界审查、接口变更确认 |
| `A_core_runtime_prompt.md` | A 核心运行时 agent | 负责 contracts、runtime、message/event/task bus |
| `B_agent_prompt_prompt.md` | B Agent 与 Prompt agent | 负责 mainagent、subagent、prompting |
| `C_memory_background_prompt.md` | C 记忆后台 agent | 负责 memory、storage、background_worker、diary、summary、heartbeat、favorability |
| `D_io_presentation_prompt.md` | D 输入表现 agent | 负责 input、channel、voice、avatar、behaviour、UI |
| `E_model_config_tools_prompt.md` | E 模型配置工具 agent | 负责 config、model_use、tools、skills |
| `F_testing_integration_prompt.md` | F 测试集成 agent | 负责 unit、integration、human_test、验收 |

## 使用方式

1. 先给所有 agent 共享 `structure.md`、`structure_design.md`、`project_assignments/01_project_norms_and_boundaries.md`。
2. 再给每个 agent 分发自己的提示词。
3. 若 agent 需要跨模块修改，必须先让 P0 审查。
4. 若 `structure_design.md` 的目录树与章节路径不一致，以章节标题、接口说明和 `project_assignments` 任务书为准。
5. 每个 agent 的最终输出都必须包含：完成内容、修改文件、接口说明、测试情况、风险和需要其他 agent 对接的事项。

## 通用禁止事项

1. 不得绕过 `MessageBus`、`EventBus`、`TaskBus`。
2. 不得跨模块直接调用内部实现。
3. 不得直接写共享文件，必须通过 `FileStore`。
4. 不得修改其他 agent 的负责目录，除非获得 P0 确认。
5. 不得破坏 `contracts` 中的数据契约。

