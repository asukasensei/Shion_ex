完成模块:
配置读取/校验/默认生成、HeartbeatConfig、ModelRegistry、LLM/TTS/Embedding provider 骨架、ToolRegistry、rw/shell 基础工具、SkillRegistry。
修改文件:
config、model_use、tools
配置项:
llm_provider、embedding、tts、avatar、storage、channels、heartbeat、tools、skills。已提供无密钥默认 config.json 和 config.example.json。
模型 provider:
默认 mock 可直接测试；LLM 支持 openai、deepseek、qwen；TTS 支持 openai、qwen、doubao；embedding 支持 qwen 和 mock。
工具接口:
ToolRegistry.call_tool() 统一返回 success/data/error/meta，记录 elapsed_ms 和 task_id。rw 做路径权限校验，写入走 FileStore；shell 支持超时并默认拦截危险命令。
Skill 加载规则:
扫描每个 skill 目录下的 skill.md/SKILL.md，支持 front matter 的 name/description/entry，单个 skill 加载失败只记录错误，不中断其他 skill。
已完成测试:
python -B -m unittest discover -s test/unit -p "test_*.py"，32 个测试通过。
另跑了 E 模块验收 smoke：默认配置生成、mock 模型、shell 工具调用、缺失 skill root 容错均通过。
未完成/风险:
真实 provider 仍是 HTTP 适配骨架，需要填入实际 url/api_key/model；DoubaoTTS 需要在配置里提供具体 endpoint。API key 未写日志，Config.sanitized() 会脱敏。
需要其他 agent 对接:
A runtime 可注入 ModelRegistry(config)；B Agent/SubAgent 可接 get_llm() 和 ToolRegistry；C 记忆层接 get_embedding()；D 表现层接 get_tts() 与 avatar 配置。