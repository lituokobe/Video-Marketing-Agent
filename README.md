# Lobster Orchestrator

一个面向多推广渠道的“龙虾项目”骨架，核心思想是：

- 全局总龙虾负责解析用户命令、路由到渠道总龙虾、汇总结果
- 每个推广渠道都有一套独立龙虾栈
- 每个渠道包含：
  - 渠道总龙虾
  - 操作龙虾
  - 多个维度分析龙虾
  - 汇总龙虾
- 所有执行动作默认先进入审批中心，只有用户确认后才真正执行

当前内置了三套示例渠道：

- 抖音 `douyin`
- 快手 `kuaishou`
- 微信视频号 `wechat_video`

当前架构已经升级为 Prompt 化龙虾：

- 每个龙虾都有自己独立的提示词文件
- 每个龙虾都通过统一 AI 客户端调用模型
- 默认使用 `mock` AI，可直接跑通
- 配置 `LOBSTER_AI_PROVIDER=deepseek` 后可切真实模型
- 调度层已经接入 LangGraph，当前会优先走图式编排；每个 `user_id` 会作为自己的 thread id，保留独立的流程状态；图里会先 hydrate 用户上下文，再并发调度渠道分析，最后统一持久化
- 顶层意图路由现在是可配置的，默认读 `config/intent_catalog.json`，可以通过 `LOBSTER_INTENT_CATALOG_PATH` 替换
- 公司介绍稿在 [COMPANY_INTRO.md](D:/php/lobster-orchestrator/COMPANY_INTRO.md)
- 上下文记忆压缩策略在 [MEMORY_CONTEXT.md](D:/php/lobster-orchestrator/MEMORY_CONTEXT.md)
- 龙虾 skill 拆分说明在 [SKILLS_MAP.md](D:/php/lobster-orchestrator/SKILLS_MAP.md)
- 规则模板说明在 [RULES_GUIDE.md](D:/php/lobster-orchestrator/RULES_GUIDE.md)
- 技术规范差异对照在 [SPEC_GAPS.md](D:/php/lobster-orchestrator/SPEC_GAPS.md)
- 广告自动化说明在 [CAMPAIGN_AUTOMATION.md](D:/php/lobster-orchestrator/CAMPAIGN_AUTOMATION.md)
- 后台任务与数据管道总说明在 [services/README.md](D:/php/lobster-orchestrator/services/README.md)

## 架构

```text
User Command
  -> Global Chief Lobster
    -> Channel Chief Lobster (douyin / kuaishou / wechat_video)
      -> Analyst Lobsters
      -> Summary Lobster
      -> Operation Lobster
    -> Approval Center
    -> Transport Adapters (Feishu / WeCom)
    -> Execute Approved Actions
```

## 目录说明

```text
src/lobster_orchestrator/
  ai/            AI 客户端，负责调用模型和兜底规则
  api/           对外 HTTP 接口、权限接口、公众号回调入口
  channels/      各渠道龙虾编排，抖音/快手/微信视频号都在这里
  connectors/    微信里、飞书里、企业微信里的消息接入适配器
  core/          运行时、权限、身份、记忆、审批、配置、日志这些底盘能力
  orchestrators/ 全局总龙虾和总调度逻辑
  platforms/     抖音/快手/微信视频号的平台 API 和执行入口
  prompts/       每个龙虾独立的 Prompt 文件
  tools/         通用工具和 mock 数据工具
  transports/    结果回传、通知、审批结果发送
```

### 各目录职责

#### `ai/`
统一封装模型调用和提示词执行。后面切真实模型，优先改这里的 [clients.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/ai/clients.py)。

#### `api/`
对外 REST 接口和 webhook 入口。常改文件有 [routes.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/api/routes.py)、[access.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/api/access.py)、[webhooks/wechat_official.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/api/webhooks/wechat_official.py)。

#### `channels/`
每个渠道的龙虾栈都放这里，负责拉数据、分析、汇总、生成动作。抖音、快手、微信视频号各自一个子目录，核心通用逻辑在 [base.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/channels/base.py)。

#### `connectors/`
把微信、飞书、企微这类外部消息格式转成项目内部统一结构。常改文件有 [wechat_official.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/connectors/wechat_official.py)、[feishu.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/connectors/feishu.py)、[wecom.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/connectors/wecom.py)。

#### `core/`
核心底座，负责身份、权限、历史、审批、日志、配置。最关键的文件是 [runtime.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/runtime.py)、[identity.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/identity.py)、[memory.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/memory.py)、[approval.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/approval.py)、[settings.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/settings.py)、[logging.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/logging.py)。

#### `core/stores/`
这里是“查库/写库”的落点。`mysql_identity.py` 和 `mysql_memory.py` 现在只做业务中间层，真正的表级 CRUD 放在 `core/stores/tables/`，业务表关联逻辑放在 `core/stores/relations/`。更详细的全项目文件职责见 [PROJECT_STRUCTURE.md](D:/php/lobster-orchestrator/PROJECT_STRUCTURE.md)。

#### `orchestrators/`
全局层调度，负责把一个用户命令分给各个渠道总龙虾。当前核心文件是 [global_lobster.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/orchestrators/global_lobster.py)。

#### `platforms/`
真正接抖音、快手、视频号报表和投放动作的入口。`douyin.py`、`kuaishou.py`、`wechat_video.py` 这三个文件后面最常改，统一接口在 [base.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/platforms/base.py)。

#### `prompts/`
每个龙虾一份独立 Prompt，方便单独调。目录结构按渠道分开，例如 `prompts/channels/douyin/`、`prompts/channels/kuaishou/`、`prompts/channels/wechat_video/`。

#### `tools/`
mock 数据、通用小工具、辅助方法。当前主要是 [marketing.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/tools/marketing.py)。

#### `transports/`
把结果回发给飞书、企微等消息工具。现在主要看 [feishu.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/transports/feishu.py) 和 [wecom.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/transports/wecom.py)。

#### `config/`
放公众号回调配置、拓扑示例这类静态配置。常用的是 [wechat_official.json](D:/php/lobster-orchestrator/config/wechat_official.json) 和 [channel_topology.example.json](D:/php/lobster-orchestrator/config/channel_topology.example.json)。

#### `tests/`
测试用例目录，后面补真实 MySQL 或真实 API 时，优先在这里补回归测试。

## 目录职责细化

这一段是给后面维护和给同事讲解时用的，直接按目录理解整个项目。

### `ai/`

- 负责 AI 模型调用这一层。
- 把龙虾的 Prompt、输入数据、兜底规则统一送去模型，再拿回结构化结果。
- 后面要切 DeepSeek 或其他兼容接口，优先改这里。

### `api/`

- 对外 HTTP 接口层。
- 放前端、公众号、飞书回调、审批接口用的路由。
- 这里只负责接收请求、校验参数、返回结果，不做业务分析。

### `channels/`

- 各个推广渠道的龙虾编排层。
- 抖音、快手、微信视频号各自的分析龙虾、汇总龙虾、操作龙虾都在这里。
- 这是“一个渠道怎么分析、怎么出方案”的主逻辑目录。

### `connectors/`

- 外部消息接入适配层。
- 负责把微信、飞书、企业微信这些外部消息格式，转换成项目内部统一命令。
- 可以理解成“消息进来的门”。

### `core/`

- 整个系统的底盘。
- 放运行时、身份、权限、历史、审批、配置、日志、模型结构这些核心能力。
- 这是项目最关键的一层。

### `core/rulesets/`

- 规则包目录。
- 按平台拆成 4 份 JSON：`common_single_rules.json`、`platform_single_rules.json`、`common_cross_rules.json`、`platform_cross_rules.json`。
- 后续新增、删除、调整规则，优先改这里对应平台的 JSON 文件。
- 具体模板和新增规则方式见 [RULES_GUIDE.md](D:/php/lobster-orchestrator/RULES_GUIDE.md)
- 每个平台规则文件里都可以先放渠道专属规则，再拼通用规则；模型会优先按渠道专属规则判断。

#### `core/runtime.py`

- 总运行时入口。
- 串起身份、权限、历史、审批、执行这一整条链路。

#### `core/models.py`

- 所有核心数据结构。
- 比如用户命令、分析结果、动作、审批单、执行结果。

#### `core/identity.py`

- 身份和权限相关的逻辑入口。
- 负责 `openid -> user_id`、权限过滤、动作权限判断。

#### `core/memory.py`

- 记忆层入口。
- 对外暴露用户历史、上下文、审批记录这些能力。

#### `core/approval.py`

- 审批中心。
- 管待确认、已确认、已执行这些状态流转。

#### `core/settings.py`

- 配置加载。
- 负责读项目根目录 `.env`、公众号配置、数据库配置。

#### `core/logging.py`

- 日志系统。
- 负责按天分文件、业务日志、读库日志、写库日志、审计日志。

#### `core/rules.py`

- 规则引擎入口。
- 负责加载 `core/rulesets/` 里的平台规则，先做单维规则评估，再做交叉规则评估，最后把规则上下文喂给大模型。

#### `core/prompts.py`

- Prompt 加载器。
- 负责按龙虾类型读对应的提示词文件。

#### `core/intent_router.py`

- 顶层意图路由器。
- 先把用户自然语言转成结构化路由，再决定 intent、operation_mode、platforms、required_skills、required_actions、是否需要沙箱、是否需要审批。
- 默认从 `config/intent_catalog.json` 读取目录，后面新增 intent / skill / 动作优先改这个 JSON。

#### `core/stores/`

- 查库和写库的落点。
- 现在身份、历史、审批、用户权限都在这里做持久化适配。
- 当前身份映射会优先查 MySQL 的 `ai-tg.user` 表，字段是 `openid` 和 `user_id`。
- 权限表如果还没建，默认返回“空策略”，也就是按全权限处理；后面再补权限表也不用改主流程。
- 现在已经按“一张表一个文件”拆到 `core/stores/tables/`，以后找表、加表都更方便。

##### `core/stores/mysql_memory.py`

- 负责会话历史、待执行方案、审批单、执行结果的业务中间层转发。
- 真正的会话/审批业务串联逻辑现在放在 `core/stores/relations/memory_relation.py`。

##### `core/stores/mysql_identity.py`

- 负责 `openid -> user_id` 映射、用户权限、动作权限、身份审计的业务中间层转发。
- 真正的身份/权限关联逻辑现在放在 `core/stores/relations/identity_relation.py` 和 `core/stores/relations/permission_relation.py`。

##### `core/stores/mysql_client.py`

- 负责 MySQL 连接辅助、SQL 日志和兼容兜底。
- 需要真实 MySQL 时，当前实现会走 `pymysql`；没有驱动时会退回兼容模式。

##### `core/stores/relations/`

- 业务表关联层，负责把多张表串成一个业务能力。
- `identity_relation.py`：`openid -> user_id`、身份绑定、身份快照。
- `permission_relation.py`：权限默认策略、平台过滤、动作过滤、是否可执行。
- `memory_relation.py`：会话历史、上下文摘要、待执行方案、审批单、执行结果的业务串联。
- 这层是 `tables/` 和 `mysql_identity.py` / `mysql_memory.py` 之间的中间层。

##### `core/stores/tables/`

- 一张表一个文件，只放表级 CRUD，不放业务判断。
- `user_table.py`：`user` 表，只负责用户映射的增删改查。
- `user_access_policies_table.py`：权限表，只负责权限记录的增删改查。
- `identity_audit_table.py`：身份审计表，只负责审计记录的增删改查。
- `messages_table.py`：会话消息表，只负责消息记录的增删改查。
- `pending_plans_table.py`：待执行方案表，只负责方案记录的增删改查。
- `approval_requests_table.py`：审批单表，只负责审批记录的增删改查。

##### `core/stores/relations/`

- 业务表关联层，负责把多张表串成一个业务能力。
- `identity_relation.py`：`openid -> user_id`、身份绑定、身份快照。
- `permission_relation.py`：权限默认策略、平台过滤、动作过滤、是否可执行。
- `memory_relation.py`：会话历史、上下文摘要、待执行方案、审批单、执行结果的业务串联。
- 这层是 `tables/` 和 `mysql_identity.py` / `mysql_memory.py` 之间的中间层。

### `orchestrators/`

- 全局总调度层。
- 总龙虾负责接命令，再分发到各渠道龙虾。
- 如果是“一个用户说一句话，系统要调用多个渠道分析”，这层最关键。

### `platforms/`

- 真正对接推广平台 API 的地方。
- 负责查报表、执行投放动作、改预算、暂停广告、恢复广告等。
- 后面接抖音、快手、微信视频号的真实接口，主要改这里。

### `prompts/`

- 每个龙虾自己的提示词文件目录。
- 可以理解成每个 skill 的说明书。
- 分析、汇总、操作龙虾都可以有各自独立的 Prompt。

### `tools/`

- 通用工具和 mock 工具。
- 主要放测试用、模拟数据、辅助函数。
- 不建议把业务主逻辑堆这里。

### `transports/`

- 结果回传层。
- 负责把分析结果、审批结果、执行结果发回飞书、企业微信等消息工具。
- 也就是“消息从哪来，就回哪去”这一层。

### `__pycache__/`

- Python 运行时缓存目录。
- 这是自动生成的，不用手工维护。

## 抖音龙虾拆分示例

当前抖音渠道已经按“一个业务维度一个龙虾”拆开：

- `douyin_impression_analyst_lobster`
  负责分析展现量、覆盖、频次和拿量能力，判断是否需要扩库存、扩版位或控频。
- `douyin_click_analyst_lobster`
  负责分析 CTR、CPC、点击量和点击吸引力，重点看封面、标题、前三秒钩子是否拉不动点击。
- `douyin_conversion_analyst_lobster`
  负责分析 CVR、CPA、转化成本和点击后链路，判断问题在落地页、表单路径还是转化承接。
- `douyin_budget_analyst_lobster`
  负责分析 ROI、预算利用率、止损线和放量空间，决定是先控损还是可以继续放量。
- `douyin_creative_analyst_lobster`
  负责分析素材衰减、文案、画面、钩子和创意疲劳，给出具体的素材替换与刷新建议。
- `douyin_audience_analyst_lobster`
  负责分析定向人群质量、低意向流量和人群浪费，决定是否收窄、排除或重建人群包。
- `douyin_schedule_analyst_lobster`
  负责分析高转化时段和低效时段的预算分配，判断是否需要把预算集中到更高效的时间段。
- `douyin_structure_analyst_lobster`
  负责分析广告组和计划结构是否重复、内耗、预算分散，给出合并、去重、重组建议。
- `douyin_anomaly_analyst_lobster`
  负责分析学习受限、审核异常、消耗突降、投放中断等异常情况，优先做排障而不是直接优化。

建议遵循“一个业务维度一个龙虾”，不要拆成“一个指标一个龙虾”，避免颗粒度太碎。

## 目录

```text
lobster-orchestrator/
  config/
  src/lobster_orchestrator/
    api/
    channels/
    core/
    orchestrators/
    tools/
    transports/
  tests/
```

## 快速开始

更完整的启动说明放在 [START.md](/D:/php/lobster-orchestrator/START.md)。

```bash
cd D:\php\lobster-orchestrator
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
uvicorn lobster_orchestrator.app:app --reload
```

基础依赖现在已经包含 `langgraph`。如果日志还提示 LangGraph 不可用，先确认你启动服务的 Python 环境和安装依赖时是同一个虚拟环境，然后重新安装一次依赖并重启服务。
LangGraph 的持久化 checkpoint 默认写到项目内的 `data/checkpoints/langgraph_checkpoints.json`。审批流程现在会先 `interrupt`，等 `POST /approvals/{request_id}/approve` 或公众号确认后再继续同一个图。

启动后可用接口：

- `GET /health`
- `GET /topology`
- `POST /commands`
- `POST /approvals/{request_id}/approve`
- `GET /memory/{user_id}`
- `GET /access/users/{user_id}`
- `PUT /access/users/{user_id}`
- `GET /access/users/{user_id}/snapshot`
- `POST /access/identity/bind`
- `GET /access/identity/{platform}/{external_user_id}`

## 示例请求

```json
{
  "text": "分析最近三天投放，给我一套预算和素材优化方案",
  "requested_by": "boss@company",
  "channels": ["douyin", "kuaishou"],
  "require_approval": true
}
```

## 设计要点

- 一个龙虾就是一个单独类，渠道内关键角色也拆成单独文件
- 每个龙虾都有单独 prompt 文件，放在 `src/lobster_orchestrator/prompts/`
- 全局总龙虾只负责编排，不直接耦合具体投放平台实现
- 默认 AI 客户端是 `mock`，会走规则引擎兜底；切到 `deepseek` 后会改走真实模型
- 平台查数和执行接口现在已经拆成 3 个文件：`src/lobster_orchestrator/platforms/douyin.py`、`kuaishou.py`、`wechat_video.py`
- 微信里发消息、飞书发消息、企业微信回调这类接入工具，现在放在 `src/lobster_orchestrator/connectors/`
- 微信公众号接入单独放在 `src/lobster_orchestrator/api/webhooks/wechat_official.py` 和 `src/lobster_orchestrator/connectors/wechat_official.py`
- 公众号回调配置放在 `config/wechat_official.json`，里面可以改 `callback_path`、`token`、`app_id`、`wechat_id`、`public_base_url`，改完重启服务即可生效
- 数据库配置现在直接写在项目根目录 `.env` 里，字段名是 `LOBSTER_DB_DRIVER`、`LOBSTER_DB_HOST`、`LOBSTER_DB_PORT`、`LOBSTER_DB_NAME`、`LOBSTER_DB_USER`、`LOBSTER_DB_PASSWORD`
- 每个 `user_id` 的历史、待审批方案和历史执行结果，默认会优先走 ClickHouse 读模型，业务写入继续走 MySQL
- 微信公众号回调的 openid 会先映射成内部 `user_id`，这个映射和用户权限继续落在 MySQL 业务库里
- 如果 ClickHouse 没有命中，关系层会回退到 MySQL，保证分析读和业务写可以分开演进
- 后端会根据 `user_id` 读取平台范围和动作权限，再决定能查哪些渠道、能执行哪些动作
- 运行日志默认写到 `LOBSTER_LOG_PATH` 指向的目录里，文件名是按天生成的 `YYYYMMDD.log`，默认可以直接写 `data`
- LangGraph 的 checkpoint 默认写到项目内的 `data/checkpoints/langgraph_checkpoints.json`，沙箱预跑默认写到 `data/sandboxes/`
- 沙箱预跑默认开启，关掉的话把 `.env` 里的 `LOBSTER_SANDBOX_ENABLED=false` 即可
- 广告自动化的公式、生命周期、巡检时间和日结总结说明放在 `CAMPAIGN_AUTOMATION.md`
- 广告自动化的核心实现放在 `src/lobster_orchestrator/core/campaigns.py`、`formulas.py`、`scheduler.py`，包含广告创建上下文、15 分钟自检、日结总结、城市/展会/平台多层汇总
- 顶层意图路由器放在 `src/lobster_orchestrator/core/intent_router.py`，路由目录默认读 `config/intent_catalog.json`，后面新增 intent / skill / 动作优先改这个 JSON
- 广告自检节奏和汇总层级默认读 `config/campaign_policy.json`，15 分钟巡检、展会级/城市级/平台级汇总都可以直接改这个 JSON
- 审批中心、待确认方案和用户会话历史现在走一层 MySQL 风格的存储适配器，数据库配置直接放在项目根目录 `.env` 里，后续你只需要把 `src/lobster_orchestrator/core/stores/mysql_memory.py` 和 `src/lobster_orchestrator/core/stores/mysql_identity.py` 里的查询逻辑继续保持真实 SQL 就行

## 整体流程图

```text
微信/飞书/HTTP 用户
        │
        ▼
公众号回调 / 接口入口
[api/webhooks/wechat_official.py] / [api/routes.py]
        │
        ▼
提取 openid / 外部用户ID
        │
        ▼
身份映射
openid -> user_id
[core/stores/mysql_identity.py::resolve_user_id]
        │
        ├── 如果没有映射：自动生成或绑定 user_id
        └── 如果有映射：直接拿历史 user_id
        │
        ▼
读取用户权限
[core/stores/mysql_identity.py::get_user_access_policy]
        │
        ▼
校验平台范围 / 动作权限
[core/stores/mysql_identity.py::filter_requested_platforms]
[core/stores/mysql_identity.py::can_execute_action]
        │
        ▼
读取历史对话
[core/stores/mysql_memory.py::get_recent_messages]
        │
        ▼
总龙虾开始调度
[core/runtime.py] -> [orchestrators/global_lobster.py]
        │
        ▼
按渠道分发
douyin / kuaishou / wechat_video
[channels/...]
        │
        ▼
平台拉报表
[platforms/douyin.py::fetch_metrics]
[platforms/kuaishou.py::fetch_metrics]
[platforms/wechat_video.py::fetch_metrics]
        │
        ▼
各维度龙虾分析
点击 / 转化 / 展现 / 预算 / 素材 / 人群 / 时段 / 结构 / 异常
[channels/base.py]
        │
        ▼
汇总龙虾总结
[channels/base.py::SummaryLobster]
        │
        ▼
操作龙虾生成动作
创建广告 / 修改广告 / 调整预算 / 暂停广告 / 恢复广告
[channels/base.py::OperationLobster]
        │
        ▼
生成待确认方案 / 审批单
[core/stores/mysql_memory.py::save_pending_plan]
[core/stores/mysql_memory.py::save_approval_request]
        │
        ▼
返回给用户
公众号 / 接口 / 前端
        │
        ▼
用户确认
“确认 approval_xxx”
        │
        ▼
审批通过
[core/stores/mysql_memory.py::update_approval_status]
        │
        ▼
真正执行动作
[channels/base.py::execute_actions]
        │
        ▼
平台执行接口
[platforms/douyin.py::apply_action]
[platforms/kuaishou.py::apply_action]
[platforms/wechat_video.py::apply_action]
        │
        ▼
写执行结果 + 写日志 + 写历史
[core/stores/mysql_memory.py::save_execution_receipt]
[core/stores/mysql_memory.py::append_message]
```

## 数据、权限和平台 API 落点

### 1. 去哪里查数据库

- 用户会话历史、待执行方案、审批单，查 `[src/lobster_orchestrator/core/memory.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/memory.py)`
- openid 和内部 `user_id` 的映射、用户平台权限、动作权限，查 `[src/lobster_orchestrator/core/identity.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/identity.py)`
- 运行时统一入口在 `[src/lobster_orchestrator/core/runtime.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/runtime.py)`，这里会先把外部身份映射成 `user_id`，再读取权限、历史、审批状态
- 微信公众号收到消息时，openid 会从 `[src/lobster_orchestrator/api/webhooks/wechat_official.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/api/webhooks/wechat_official.py)` 解析出来，再交给 runtime 统一处理

### 2. 用户权限怎么取

- 当前权限按 `user_id` 存储
- `IdentityStore.get_user_access_policy()` 会读取这个用户能看的平台范围和能做的动作
- `IdentityStore.filter_requested_platforms()` 会过滤用户本次请求里能访问的平台
- `IdentityStore.can_execute_action()` 会判断这个动作类型能不能执行
- 对外接口在 `[src/lobster_orchestrator/api/access.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/api/access.py)`，可以直接查和改用户权限

### 3. 用户数据和历史怎么取

- 某个用户的历史消息和待审批记录，访问 `GET /memory/{user_id}`
- 某个用户的权限，访问 `GET /access/users/{user_id}`
- 某个用户的完整身份快照，访问 `GET /access/users/{user_id}/snapshot`
- openid 和 `user_id` 的绑定关系，访问 `GET /access/identity/{platform}/{external_user_id}`

### 4. 抖音、快手、微信 API 从哪里接

- 抖音巨量引擎的报表和投放入口，写在 `[src/lobster_orchestrator/platforms/douyin.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/platforms/douyin.py)`
- 快手的报表和投放入口，写在 `[src/lobster_orchestrator/platforms/kuaishou.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/platforms/kuaishou.py)`
- 微信视频号相关平台能力，写在 `[src/lobster_orchestrator/platforms/wechat_video.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/platforms/wechat_video.py)`
- 平台统一抽象接口在 `[src/lobster_orchestrator/platforms/base.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/platforms/base.py)`
- 微信公众号的消息接入和回调处理，写在 `[src/lobster_orchestrator/api/webhooks/wechat_official.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/api/webhooks/wechat_official.py)` 和 `[src/lobster_orchestrator/connectors/wechat_official.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/connectors/wechat_official.py)`
- 飞书、企业微信、普通微信消息适配，写在 `[src/lobster_orchestrator/connectors/](D:/php/lobster-orchestrator/src/lobster_orchestrator/connectors)` 和 `[src/lobster_orchestrator/api/webhooks/chat.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/api/webhooks/chat.py)`

### 5. 读写分离、ClickHouse 和 CDC

现在这套项目已经按“**MySQL 写入、ClickHouse 读取、CDC 同步**”的方向拆好了：

- **MySQL** 继续作为业务写库，负责身份、权限、审批、广告配置、执行状态这些写操作。
- **ClickHouse** 作为分析读库，负责历史投放、城市/展会/平台汇总、日结、自学习摘要这些查询。
- **CDC 同步** 通过单独的 `services/cdc_sync/` 服务接 Kafka 变更流，把 MySQL 的增删改同步到 ClickHouse。
- CDC 同步服务的独立启动说明写在 `[services/cdc_sync/README.md](D:/php/lobster-orchestrator/services/cdc_sync/README.md)`。

### 6. Kafka / Flink / Spark 在这套系统里各自放哪里

- **Kafka**：作为数据总线，放在 MySQL 和分析/同步/计算服务之间。Debezium 或 Canal 先把 MySQL binlog 推到 Kafka，`services/cdc_sync/` 再消费 Kafka，把数据写入 ClickHouse。
- **Flink**：作为实时流计算层，适合放在 Kafka 之后、ClickHouse 之前。它负责实时聚合、窗口统计、15 分钟自检指标、实时预警和广告生命周期阶段变化。
- **Spark**：作为离线批计算层，适合放在 ClickHouse 历史明细之上，做日结、周结、月结、历史重算、自学习摘要、跨城市/跨展会的大范围分析。

这三层和当前项目的对应关系是：

- `services/cdc_sync/`：Kafka 消费 + ClickHouse 写入
- `analytics/`：ClickHouse 读模型
- `services/streaming/`：Flink 实时流计算骨架，承接 15 分钟自检和实时异常检测
- `services/batch/`：Spark 离线批计算骨架，承接零点自我进化和历史重算

当前代码里还没有真正接 Flink / Spark 的执行器，但项目结构已经预留了位置，后面可以直接挂实时和离线计算结果。

项目里已经把分析读层接入到了这些位置：

- `[src/lobster_orchestrator/analytics/clickhouse_store.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/analytics/clickhouse_store.py)`：ClickHouse HTTP 读层。
- `[src/lobster_orchestrator/core/stores/relations/memory_relation.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/stores/relations/memory_relation.py)`：会话、审批、执行结果的 ClickHouse 优先读取。
- `[src/lobster_orchestrator/core/stores/relations/campaign_relation.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/stores/relations/campaign_relation.py)`：广告/展会历史与汇总的 ClickHouse 优先读取。
- `[src/lobster_orchestrator/core/settings.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/settings.py)`：ClickHouse 读库配置读取。
- `[services/cdc_sync/sync_worker.py](D:/php/lobster-orchestrator/services/cdc_sync/sync_worker.py)`：CDC 同步 worker 骨架，后面接 Debezium/Canal + Kafka。
- CDC worker 现在已经有独立入口，默认从 Kafka 消费并批量写 ClickHouse；`LOBSTER_CDC_MODE=stdin` 时可用 stdin 做本地验证。

推荐的落地方式是：

1. 业务服务只写 MySQL，不做双写。
2. Debezium  订阅 MySQL binlog。
3. Kafka 作为变更缓冲层。
4. `services/cdc_sync/` 消费 Kafka 事件，批量写 ClickHouse。
5. 项目读历史、做自检、做城市/展会汇总时优先查 ClickHouse，查不到再回退 MySQL。

如果你要继续扩展，后面只需要：

- 改 `analytics/` 里的 ClickHouse 读模型。
- 改 `services/cdc_sync/` 里的同步映射。
- 保持 `core/stores/tables/` 只负责 MySQL 表级 CRUD。
- 保持 `core/stores/relations/` 只负责业务串表逻辑。

## 和技术规范的差异

如果你要对照《会展AI投流策略中台_技术开发规范_V2》，直接看 [SPEC_GAPS.md](D:/php/lobster-orchestrator/SPEC_GAPS.md)。

简版结论：

- 已经有：意图路由、LangGraph、规则引擎、MySQL 写库、ClickHouse 读库、CDC 骨架、15 分钟自检、零点自我进化上下文、城市/展会/平台汇总。
- 还缺：真正的 Flink/Spark 运行时、API 契约目录、Feature Store、MinIO、隐私计算、K8s 运维脚本。

## 新增渠道

如果你要新增一个推广渠道，比如 `new_channel`，通常要改这些地方：

- 新建 `src/lobster_orchestrator/platforms/new_channel.py`，在这里写这个渠道的报表获取和投放操作入口，也就是 `fetch_metrics()` 和 `apply_action()`
- 新建 `src/lobster_orchestrator/channels/new_channel/` 目录，里面放 `channel_chief_lobster.py`、`operation_lobster.py`、`summary_lobster.py` 和各个分析龙虾文件
- 新建 `src/lobster_orchestrator/channels/new_channel/__init__.py`，负责把平台 client、Prompt、各龙虾组装成一个 `ChannelLobsterStack`
- 修改 `src/lobster_orchestrator/bootstrap.py`，把新渠道加入 `channels = {...}` 注册表
- 新建 `src/lobster_orchestrator/prompts/channels/new_channel/`，给每个龙虾补独立 Prompt 文件
- 修改 `README.md` 和 `config/channel_topology.example.json`，把新渠道说明补进去

## 新增消息接入渠道

如果你要新增一个消息接入渠道，比如微信、飞书、企业微信这类，通常要改这些地方：

- 新建 `src/lobster_orchestrator/connectors/new_chat.py`，负责解析入站消息、组装出站消息、封装平台字段映射
- 新建 `src/lobster_orchestrator/api/webhooks/new_chat.py`，把平台回调转成统一的消息结构，或者转成 `UserCommand`
- 修改 `src/lobster_orchestrator/api/routes.py` 或 webhook 路由注册，把新接入渠道挂进去
- 如果这个接入渠道还要发回执、确认卡片、审批通知，再在 `src/lobster_orchestrator/transports/` 里补对应的通知实现
- 如果要做签名校验、事件订阅、消息解密，优先放在 `connectors/`，不要写进总龙虾里

## 某个渠道新增龙虾

如果某个渠道里要新增一个新龙虾，比如抖音新增一个 `comment_analyst_lobster`，通常要改这些地方：

- 新建对应的龙虾文件，比如 `src/lobster_orchestrator/channels/douyin/comment_analyst_lobster.py`
- 新建对应的 Prompt 文件，比如 `src/lobster_orchestrator/prompts/channels/douyin/comment_analyst_lobster.md`
- 在该渠道的 `__init__.py` 里把这个龙虾实例化并放进 `analysts`、`summary_lobster` 或 `operation_lobster` 的装配里
- 如果这个龙虾要参与分析结果输出，更新 `channels/base.py` 里的通用分析逻辑或规则兜底
- 如果这个龙虾会产出新动作，确认 `platforms/douyin.py` 里的执行入口已经支持这些动作类型
- 如果这个龙虾只是展示用，也要把它的职责和指标写进 README，避免后面大家搞混

## AI 配置

默认不开真实模型，直接可跑：

```powershell
$env:LOBSTER_AI_PROVIDER="mock"
```

如果要接真实模型：

```powershell
$env:LOBSTER_AI_PROVIDER="deepseek"
$env:LOBSTER_OPENAI_BASE_URL="https://deepseek/v1"
$env:LOBSTER_OPENAI_MODEL="v4"
$env:LOBSTER_OPENAI_API_KEY="你的key"
```

如果真实模型调用失败，会自动回退到 mock 规则引擎，保证链路不中断。
## 下一步建议
