# Shion_ex 多人协作分工文档

本目录用于将 Shion_ex 项目拆分给多名开发者或多个 agent 并行完成。所有任务均以 `structure.md` 和 `structure_design.md` 为参考，以 `structure_design.md` 中定义的目录、契约和调用链为优先依据。

## 文件索引

| 文件 | 用途 | 主要读者 |
| --- | --- | --- |
| `01_project_norms_and_boundaries.md` | 项目公共规范、数据边界、输出接口、冲突规则 | 全体人员 |
| `02_execution_order.md` | 总体开发顺序、里程碑、依赖关系 | 项目负责人、集成负责人 |
| `03_core_runtime_assignment.md` | contracts、runtime、message/event/task bus 分工 | 核心运行时负责人 |
| `04_agent_prompt_assignment.md` | mainagent、subagent、prompting、任务链路分工 | Agent 负责人 |
| `05_memory_background_assignment.md` | memory、storage、background_worker、diary、summary、heartbeat 分工 | 记忆后台负责人 |
| `06_io_presentation_assignment.md` | input、channel、voice、avatar、behaviour、UI 分工 | 输入表现负责人 |
| `07_model_config_tools_assignment.md` | model_use、config、tools、skills 分工 | 基础能力负责人 |
| `08_testing_integration_assignment.md` | 测试、集成、验收、性能观测分工 | 测试集成负责人 |

## 推荐角色

| 角色编号 | 角色名称 | 负责文件 |
| --- | --- | --- |
| P0 | 项目协调与架构守门 | 全部文档，重点 `01`、`02` |
| A | 核心运行时负责人 | `03_core_runtime_assignment.md` |
| B | Agent 与 Prompt 负责人 | `04_agent_prompt_assignment.md` |
| C | 记忆与后台负责人 | `05_memory_background_assignment.md` |
| D | 输入、渠道与表现负责人 | `06_io_presentation_assignment.md` |
| E | 模型、配置与工具负责人 | `07_model_config_tools_assignment.md` |
| F | 测试、集成与质量负责人 | `08_testing_integration_assignment.md` |

## 协作原则

1. 所有跨模块数据必须使用 `contracts` 中定义的结构。
2. 所有实时交互只通过 `MessageBus` 进入主链路。
3. 所有后台写入和整理任务只通过 `EventBus` 进入后台链路。
4. 所有长任务只通过 `TaskBus` 或兼容任务事件进入 subagent 链路。
5. 各负责人不得直接修改其他负责人模块内部实现，除非先修改公共契约并通知相关负责人。
6. 任何模块完成后，都必须提供最小可运行示例或测试入口。
7. 若 `structure_design.md` 的目录树与后续章节标题路径存在不一致，以章节标题、接口说明和本目录任务书为准；最终落地前由 P0 统一确认路径。

## 交付顺序

最小可运行链路应按以下顺序交付：

```text
contracts
 -> FileStore
 -> MessageBus/EventBus/TaskBus
 -> Config/ModelRegistry mock
 -> input CLI
 -> StateBuilder
 -> ChatPromptComposer
 -> MainAgent mock/real
 -> MessagePoster CLI
 -> session_write
 -> memory/recent
 -> subagent/tools
 -> voice/avatar
 -> heartbeat/diary/summary/favorability
 -> full integration tests
```
