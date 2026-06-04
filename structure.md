
# Shion_ex
    设计目标：旨在创造一款长期陪伴用户的数字伴侣，能够随时间共同磨合，逐渐加深了解，同时具备完成广泛简单任务的能力，自主随机行动，主动找出话题与用户聊天的能力，旨在给用户带来丰富的情感体验和交互满足，本项目目前定位是开源自部署项目。
    体验期望：实时通话对话，视听符合直觉，能感觉到关系的变化，数字伴侣真的记住了用户
    未来展望：1. 增加养成式玩法，多聊天，多积累记忆和加深了解，可以解锁特殊事件或特殊表情等。会有图像模型上的变化，事件变换如：表白事件，约会事件（玩游戏）等。图像变化如：刚开始时虽然亲切温柔但有疏离感，表情比较僵硬。关系非常好后，表情更生动，表达更自然，会有脸红等表情。
    1. 开发专门有适配该agent接口的游戏。3.功能成熟后可考虑升级为企业级项目



整体：系统启动
    ->系统完成加载每次启动必完成事件，数据库连接，图像化界面启动
        ->后台任务持续扫描
            ->
        ->加载循环
            ->用户输入（若为主入口先调用input模块）
            ->heartbeat输入
                ->统一进入输入消息总线，处理为统一格式
                    ->消息进入消息队列
                    ->agent任务完成结果进入消息总线
                        ->当消息总线不为空时，将消息依次（有无更好处理方案）派发
                            ->将消息进行state处理
                                ->根据消息发送对象：agent/user，将消息进行不通compose处理
                                    ->mainagent处理消息
                                        ->判断是否需要subagent处理，若需要，发送任务至subagent
                                            ->调用工具链
                                                ->工具链返还工具结果....
                                                    ->将最终结果传入message总线
                                                    ->将超时信息传入message总线
                                        ->传至event层进行处理
                                            ->传入backgroud_worker工作




## /Agent：主接口

### /mainagent
    mainagent.py :主agent主程序
        主要类：Mainagent:    
            接收：
                1. compose.py生成的完整提示词
            处理：
                1. 调用get_llm_response生成回复，返回格式
                   1. {is_task:true/false,final_response:""mental_activity（在考虑是否添加，或添加到哪个位置合适，不能影响输出速度）:"",}
                2. 检测任务选项是否为真
                   1. 若为真：异步调用subagent,subagent完成任务后将结果返还到消息总线
                3. 返回本次对话的final_response，channel_id传入到message_post层
                4. final_text进行处理
                5. 传输入视听表达层
                6. 将该次对话记录{user:"",agent:""}传入event层，event类别为session_write.
    handle_final_text.py:处理最终的final_text，旨在让消息回复去ai味，也减少语音生成所需事件
        接收final_text
        若final_text字数小于50字，按标点符号对文字进行分块

         

### /subagent
    subagent.py ：subagent主程序
        调用compose_agent层得到提示词
        超时检测
    log.json ：agent处理任务的日志

## /event 事件总线：负责对各类事件进行统一处理再由background_worker进行分发
主链路只投递事件，事件消费者处理，不处理视听表达相关事务，该部分不由background_worker处理
    event.py : 定义事件类
        1. type:session_write/task_log_write/
        2. event_id
        3. type:immediate/normal
        4. 

    even_bus.py : 事件总线，存放需要完成的事件


## input：主入口的输入层
    input.py ：主链路模型输入的入口,输出最后的文字

### voice_input ：处理语音输入功能
    handle_voice.py : 处理输入的语音
    collect.py : 收集语音，负责判断何时派发给agent总线




## behaviour
generate_voice_avatar:判断是否生成语音，图像表达事件(根据消息传入渠道是否为)，调用下面两层接口，生成图像和语音参数
将图像表达和语音事件对齐后发出

        

### /voice ：声音表现层
    1. voice.py:Class voice
        包含：voice_chunk:检测分块的字数，若小于等于2字，则与下一块进行合并，处理好的结果放进最终数组
        generate_voice.py：调用voice模块，按数组顺序依次生成语音，语音生成后，自动播放
    2. /.output:缓存声音文件位置




### /avatar :图像表现层 ：live2d的图像表现层
处理图像表达相关事件，通过cubism_websdk实现，实现网页的透明化，留下live2d模型和对话框，对话框可隐藏，连接到主入口

    1. web_server : 连接端口，post事件
    2. /ts :前端代码，live2d模型渲染，窗口透明化，生成端口




## /state
    state.py:整合消息
        主要类:MessageState:
            接收：调用recent_storage的文件
                1. section:最近的对话消息
                2. recent:压缩后的消息
                3. media:传入的媒体文件
                4. diary:最新更新的日记
                5. memory:多层次的记忆
                6. intent:每日初始时为空，不随意判断，多段对话后从analyze_short获取
                7. userid: 目前固定为01
                8. time_now: 当前时间
                9. channel_id : 消息渠道id
                10. 




## /prompting :上下文的拼接，负责拼接记忆对话信息等
    chat_compose.py:对用户发出的消息进行拼接
        接收：state类的返回，diary的读取
        发出：最终mainagent收到的提示词，字典（json）格式，包括section最近会话,recent近期压缩,related_memory相关记忆，对话氛围，当前对话
    task_compose.py:用于任务的提示词拼接



## /memory :记忆层：负责记忆相关的存储
数据库设计：设置多种记忆渠道，保证某一数据库无法适用后不会导致记忆系统瘫痪
设计合理的遗忘机制
数据库结构：
    记忆大分类:short,medium,long
    角色分类：user,agent
    类别分类：emotion,event,relationship,personal_information,preference,negative_memory
    api_layer.py：记忆接口，包含读取记忆，存入记忆等操作
    extract.py:记忆提取接口,以某种方式归类抽象记忆

### /diary :日记功能，精简
diary.py:日记能力
    日记要求：要精简，控制在100到300字之间，突出用户与agent间的关系变化，与理解加深的过程。"我今天与他/她干了什么事。。聊了什么。。我原本以为他是怎么样的,今天有了什么新的看法，突出积累和变化"
        调用compose_diary函数，读取上一日（最新未读）的diary,，组成日记提示词，system提示词应该与主agent保持一致
        每日早上检查is_diary,是否为真，若不为真，则创建日记，日记创建成功后，is_diary = true
/.storage 存储每日的日记更新，日记名称为：对应日期.md

### /storage_client :数据库接口
    chroma.py:执行对chroma数据库的直接修改
        1. 存入操作
           1. 接受信息如
        2. 根据对应信息取出数据库的操作
    qdrant.py：执行对qdrant数据库的直接修改
        1. 存入操作
           1. 接受信息如
        2. 根据对应信息取出数据库的操作
    neo4j.py:执行对neo4j数据库的操作
        3. 存入操作
        4. 根据对应信息读取图数据库的消息




### /memory_tiers：负责设计分层级和类别的记忆存储
    数据库分类:
    base_mixed.py:执行对需要结合向量数据库和图数据库的两种数据库的混合提取接口


### /recent_storage :储存最近的对话消息
    handle_recent.py : 

   
    session.json : 存储最近的对话
    recent.json :存储最近依次压缩过的对话
    daily.json :存储今日内所有的压缩消息以及最后还未压缩的对话
    task.json :记录单次任务的日志


## /message ：信息接收层 ：负责接收各渠道的消息，汇合成统一标准形式
    message.py：统一各个渠道的消息 
        class message: message，media_data,channel_id,user_id,time，identity:user/task_agent/heartbeat_suggestion
    message_bus.py: 消息总线，各渠道的消息汇总到该消息总线上
    message_post.py: 将消息派发到对应渠道
        接收主agent发送的消息，若



### /channel:负责添加各个社交软件渠道，如：qq,企业微信等
    qq.py:qq频道的接入




## /ui ：前端页面配置，方便c端用户调参
通过前端页面能直接修改config.json或其余配置项的参数和配置等
包括llm设置，avatar设置,TTS设置，channel设置



## /background_worker:后台任务，负责每日的记忆整理，或heartbeat机制等任务,不要影响主agent链路以避免造成延迟

整体分为
    1. 启动处理，启动程序后就确认是否达到处理要求，若达到处理要求，则进行处理。
    2. 实时扫描处理，实时进行扫描，观察是否达到处理需求，若达到，则进行处理
    3. 立即处理：传入后立即进行异步处理

    background_worker.py class BackgroundWorker 统一启动后台工作任务
    handle_event.py event事件


### /memory_handle
该部分处理系统的遗忘任务
    handle_memory.py 后台处理记忆存入数据库相关操作
    handle_recent.py:
        json.load(session.json)
        1. 读取session.json,判断最近消息条数是否有十条或字数是否过多，若是，将前五条消息交给记忆压缩agent,成功压缩后，下一轮：消除前8条消息，将压缩消息加入到daily.json文件中，替换session.josn和recent.json的内容
        2. 返回：{"recent":现在recent.json的内容,"现在last_messege":recent.json内的内容}
    handle_database_memory.py:后台整理记忆，优化较长和长期数据库的内容,同时执行遗忘机制等


### /heartbeat:自主任务
这是设计的重点之一，让agent"活过来"的关键之一，应该完成如下任务:
    1. 设定一定的频率范围，从日期，时间，用户兴趣等，近期情绪话题，实时截屏，好感度事件等，主动发出话题
    2. 该部分时间是一个重要衡量标准，涉及确认是否发送事件，也可以
    3. 记录反馈
        用户回复/用户忽略/用户表达喜欢/讨厌，记录为json格式
    4. 截屏事件比较特殊，讲究实时性，用户可自行设置频率，确认进行要用截屏信息发起话题后，积累足够信息，就可以直接发起事件
    heartbeat.py:定义heartbeat自主任务，包括自动找话题和用户设定的具体任务
    should_trigger_heartbeat.py:激活自主行为


### /screencapture:实时截屏
    screencapture.py : 截取屏幕内容
    /.screenshot : 暂存截屏内容，适用完自动删除


### /summary :
    daily.py:上一天的汇总总结
        检查是否已经总结，若为false
        读取daily.json文件
    analyze_short.py:积累一定信息后，分析用户当个时段的情感心理需求，该部分
    analyze_long.py:长期的用户情感心理需求分析

    



## /config :统一的配置层，包括llm,tts,图像live2d模型位置，数据库等的配置
    config.py :class Config
        1.检查本地c盘是否存在config.json文件，若不存在，则以config.example.json创建配置文件
        2.读取config.json中的配置
        3.每种配置的输出函数
            get_llm_provider()  返回字典{"provider":"","model":"","url":"","api":""}
            get_embedding()  返回字典{"provider":"","model":"","url":"","api":""}
            get_tts() 返回字典{"provider":"","model":"","url":"","api":""}
            get_avatar() 返回用户自定义的live2d表情参数等内容
    config_heartbeat：读取heatbeat相关配置
    config.example.json :配置的示例文件，包括llm,tts
    mainagent.md : 主agent的提示词，是性格方面，可被主agent主动修改

                

                

## /model_use :统一的模型使用层，对模型api的调用统一使用该层

model.py：class LLM_Model,Embedding_Model,TTS_Model
    读取对应的config中模型相关的配置
    get_（对应类型）_response（prompt,json）:接受对应提示词和返回格式，调用模型得到回复

### model：不同供应商的调用

### llm:语言模型调用(采用流式输出) 
输入：api,model,url，
    openai.py  class OpenAILLM()
    deepseek.py class DeeoseekLLM()
    qwen.py class QwenLLM()
    

### tts:语音模型调用
    qwen.py  class QwenTTS()
    openai.py class OpenAITTS()
    doubao.py class DoubaoTTS()


### embedding:向量模型调用
    qwen.py class QwenEmbedding()




## /favorability :好感度系统
为了体现agent与用户逐渐熟悉的过程，突出因两人的经历而产生的"变化"，可以提供更多的满足感。
好感度涨幅要适中，这方面可以交给llm判断或有严格的算法计算。
好感度不影响agent执行任务，会影响对话的亲密程度。
好感度维度
{
  "favorability": ,
  "trust": ,
  "familiarity": ,
  "dependency": ,
  "intimacy_stage": ""
}
relationship_event.py 关系事件触发器
/ravorability_event :存入对应事件的关键词

## /tools


### /base_tool:基础的必备工具，此类工具是用其余工具或skills的基础，应该无条件加载读取
    rw.py
        最基础的读写工具
    shell.py
        最基础的调用命令行的工具



### /skills ：考虑到社区丰富性，skill.md的格式可参考openclaw以及hermes，对skill.md文件的处理可围绕这个格式来参考，进行处理
    skill.py：skill加载总线
        1. Skill:标准化每个skill,每个skill包括name，description,path
        2. skill_load: 加载skill，
        3. skill_list: 列出skill,包括每个skill的名称和描述

    不同的skill文件夹，每个文件夹包括skill.md文件




## /test :测试文件
测试每个文件执行的正确性，系统测试
除此以外我想在自己测试时，知道每个步骤的延迟，合理补全该部分测试
### /human_test:人为测试
人为测试部分包括：
    1. database_manual :手动输入语句，调用数据库查询链路，输出对应的记忆文字
    2. tts_manual : 手动输入语句，调用tts模型，输出语音并播放
    3. llm_text_manual : 禁用数据库和tts和图像表达，单独对文字链路进行测试
    4. avatar_manual: 手动输入语句，调用表情链路生成表情
    5. channel_manual: 从对应渠道输入消息，返回处理好的message_bus



## loop.py：agent运行总线
    1. 进入while循环
    2. 判读是否输入exit/quit，若输入则退出，否则继续循环
    3. 用户输入
    4. message_bus队列弹出最新消息
    5. 弹出一条消息进行state处理
    6. 调用mainagent进行处理
    7. 调用，对话发送事件


## main.py:
    1. 持续运行后台程序
    2. 加载前端图形页面
    3. 开始主循环



## question:
涉及文件修改如何确保不冲突


阅读structure_design.md和rule.md，将改架构根据功能板块和模块拆分成不同的.md文件，每个文件要包含自身模块链路描述，具体板块的架构和功能描述。与其余文件模块的接口