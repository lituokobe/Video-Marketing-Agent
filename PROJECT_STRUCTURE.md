# 项目文件职责总表

这份文档用于快速查看整个 `lobster-orchestrator` 项目里每个文件是做什么的。

如果你只想看数据库层，请继续看 README 里的 `core/stores` 说明。

## 根目录

- `README.md`：项目总说明、运行方式、架构图、目录说明入口。
- `START.md`：启动和运行步骤。
- `COMPANY_INTRO.md`：给公司同事介绍项目的说明稿。
- `MEMORY_CONTEXT.md`：上下文记忆分层说明。
- `SKILLS_MAP.md`：龙虾和 skill 的映射表。
- `RULES_GUIDE.md`：规则模板、示例和新增规则说明。
- `CAMPAIGN_AUTOMATION.md`：广告自动化、生命周期和巡检说明。
- `PROJECT_STRUCTURE.md`：整个项目文件职责总表。
- `.env.example`：环境变量模板。
- `.env`：本地实际运行配置。
- `pyproject.toml`：Python 项目依赖和打包配置。
- `.gitignore`：Git 忽略规则。

### `services/`

- `README.md`：后台任务与数据管道总说明。
- `cdc_sync/README.md`：MySQL -> Kafka -> ClickHouse 同步说明。
- `cdc_sync/sync_worker.py`：CDC 消费和 ClickHouse 批量写入骨架。
- `streaming/README.md`：Flink 实时流计算说明，主要承接 15 分钟自检、实时聚合、异常检测。
- `streaming/flink_jobs.json`：实时作业清单，后面可作为 Flink Job 提交和调度的配置源。
- `streaming/flink_job_contracts.md`：Flink 作业输入输出契约。
- `batch/README.md`：Spark 离线批计算说明，主要承接日结、零点自我进化、历史重算。
- `batch/spark_jobs.json`：离线作业清单，后面可作为 Spark Job 提交和调度的配置源。
- `batch/spark_job_contracts.md`：Spark 作业输入输出契约。

### `config/`

- `wechat_official.json`：公众号回调的实际配置。
- `wechat_official.example.json`：公众号配置模板。
- `channel_topology.example.json`：渠道拓扑示例。
- `intent_catalog.json`：顶层意图路由目录，新增 intent / skill / 动作优先改这里。
- `campaign_policy.json`：广告自检节奏和汇总层级配置，优先改这里控制 15 分钟巡检和多层汇总。

### `tests/`

- `test_identity.py`：身份映射相关测试。
- `test_global_lobster.py`：全局调度相关测试。

### `data/`

- `lobster_memory.sqlite3`：本地会话/记忆缓存文件。
- `lobster_identity.sqlite3`：本地身份/权限缓存文件。
- `lobster.log`：默认总日志文件。
- `20260530.log`、`20260531.log`：按天日志文件示例。

### `src/lobster_orchestrator.egg-info/`

- `PKG-INFO`：包元信息。
- `SOURCES.txt`：打包文件清单。
- `requires.txt`：依赖清单。
- `top_level.txt`：顶层包名。
- `entry_points.txt`：入口点信息。
- `dependency_links.txt`：依赖链接信息。

## `src/lobster_orchestrator/`

### 顶层入口

- `__init__.py`：包初始化。
- `__main__.py`：`python -m lobster_orchestrator` 入口。
- `app.py`：FastAPI 应用对象入口。
- `bootstrap.py`：装配 runtime、store、AI、prompt 的启动入口。
- `cli.py`：命令行入口。

### `ai/`

- `__init__.py`：AI 子模块初始化。
- `clients.py`：AI 模型客户端和 mock/真模型切换。

### `api/`

- `__init__.py`：API 子模块初始化。
- `routes.py`：核心 HTTP 路由，例如 `/commands`、审批接口等。
- `access.py`：权限和身份查询接口。
- `schemas.py`：API 请求/响应结构。

#### `api/webhooks/`

- `__init__.py`：webhook 子模块初始化。
- `chat.py`：通用聊天回调入口。
- `wechat_official.py`：微信公众号回调入口。

### `channels/`

- `__init__.py`：渠道包初始化。
- `base.py`：渠道龙虾通用编排基类。

#### `channels/douyin/`

- `__init__.py`：抖音渠道组装入口。
- `channel_chief_lobster.py`：抖音总龙虾。
- `operation_lobster.py`：抖音操作龙虾。
- `summary_lobster.py`：抖音汇总龙虾。
- `impression_analyst_lobster.py`：展现分析龙虾。
- `click_analyst_lobster.py`：点击分析龙虾。
- `conversion_analyst_lobster.py`：转化分析龙虾。
- `budget_analyst_lobster.py`：预算分析龙虾。
- `creative_analyst_lobster.py`：素材分析龙虾。
- `audience_analyst_lobster.py`：人群分析龙虾。
- `schedule_analyst_lobster.py`：时段分析龙虾。
- `structure_analyst_lobster.py`：结构分析龙虾。
- `anomaly_analyst_lobster.py`：异常分析龙虾。

#### `channels/kuaishou/`

- `__init__.py`：快手渠道组装入口。
- `channel_chief_lobster.py`：快手总龙虾。
- `operation_lobster.py`：快手操作龙虾。
- `summary_lobster.py`：快手汇总龙虾。
- `audience_analyst_lobster.py`：快手人群分析龙虾。
- `budget_analyst_lobster.py`：快手预算分析龙虾。
- `creative_analyst_lobster.py`：快手素材分析龙虾。

#### `channels/wechat_video/`

- `__init__.py`：视频号渠道组装入口。
- `channel_chief_lobster.py`：视频号总龙虾。
- `operation_lobster.py`：视频号操作龙虾。
- `summary_lobster.py`：视频号汇总龙虾。
- `audience_analyst_lobster.py`：视频号人群分析龙虾。
- `budget_analyst_lobster.py`：视频号预算分析龙虾。
- `content_analyst_lobster.py`：视频号内容分析龙虾。

### `connectors/`

- `__init__.py`：接入包初始化。
- `base.py`：接入器通用基类。
- `feishu.py`：飞书接入适配。
- `wechat.py`：微信通用接入适配。
- `wecom.py`：企业微信接入适配。
- `wechat_official.py`：微信公众号消息接入适配。

### `core/`

- `__init__.py`：核心包初始化。
- `agents.py`：Agent 相关装配。
- `approval.py`：审批中心。
- `identity.py`：身份和权限入口。
- `campaigns.py`：广告目标解析、生命周期判断、自动巡检上下文。
- `intent_router.py`：顶层意图路由器，把自然语言转成结构化 intent / skills / operation mode。
- `langgraph_flow.py`：LangGraph 编排入口。
- `logging.py`：日志系统。
- `memory.py`：用户记忆和会话入口。
- `models.py`：核心数据模型。
- `formulas.py`：投放公式计算和指标换算。
- `prompts.py`：Prompt 加载器。
- `registry.py`：组件注册。
- `rules.py`：规则引擎入口，加载 `core/rulesets/` 的平台 JSON 规则，先算单维规则，再算交叉规则，再把规则上下文喂给模型。
- `rulesets/`：平台规则包目录，按平台拆成 4 份 JSON（`common_single_rules.json`、`platform_single_rules.json`、`common_cross_rules.json`、`platform_cross_rules.json`），后续新增/调整规则优先改这里对应平台的 JSON。
- `scheduler.py`：广告巡检时间表、日结时间和检查窗口。
- `runtime.py`：总运行时入口。
- `settings.py`：配置读取。
- `sandbox.py`：每个用户的沙箱预跑和预览落盘。

### `analytics/`

- `__init__.py`：分析读层初始化。
- `clickhouse_store.py`：ClickHouse 读模型，优先读取历史、汇总、自检数据。

#### `core/stores/`

- `__init__.py`：stores 导出入口。
- `mysql_client.py`：MySQL 长连接、执行器、数据库缓存。
- `mysql_identity.py`：身份和权限中间入口。
- `mysql_memory.py`：会话和审批中间入口。
- `table_utils.py`：表名、时间、JSON 工具。
- `analytics_store`：挂在 memory store 上的 ClickHouse 分析读层实例，给关系层做读优先 fallback。

##### `core/stores/relations/`

- `__init__.py`：关系层导出入口。
- `identity_relation.py`：`openid -> user_id`、身份绑定、身份快照。
- `permission_relation.py`：权限策略、平台过滤、动作过滤。
- `memory_relation.py`：消息、方案、审批、执行结果的串表逻辑。

##### `core/stores/tables/`

- `__init__.py`：表级 CRUD 导出入口。
- `user_table.py`：`user` 表。
- `user_access_policies_table.py`：`user_access_policies` 表。
- `identity_audit_table.py`：`identity_audit` 表。
- `messages_table.py`：`messages` 表。
- `pending_plans_table.py`：`pending_plans` 表。
- `approval_requests_table.py`：`approval_requests` 表。

### `core/campaigns.py` / `core/formulas.py` / `core/scheduler.py`

- `CampaignSpec`：把“预算、目标成本、城市、时间窗”解析成结构化投放目标。
- `FormulaSnapshot`：把原始指标换算成 CTR、CPC、CVR、CPA、ROI、预算利用率等统一口径。
- `CampaignContext`：把公式、生命周期阶段、巡检窗口、日结窗口、多层汇总层级、15 分钟自检计划和优化重点打包成模型上下文。
- `build_campaign_context()`：给每次分析/汇总/操作补上自动化投放上下文。
- `build_rollup_layers()`：生成广告 / 平台城市 / 展会城市 / 展会平台 / 展会全平台 / 城市全平台 / 平台全城市这些汇总层级。
- `build_daily_learning_digest()`：给日结总结和自我进化提供数据基础。

### `orchestrators/`

- `__init__.py`：调度包初始化。
- `global_lobster.py`：全局总龙虾调度入口。

### `platforms/`

- `__init__.py`：平台包初始化。
- `base.py`：平台统一接口定义。
- `mock_base.py`：mock 平台基类。
- `mock.py`：mock 平台实现。
- `douyin.py`：抖音平台报表和执行入口。
- `kuaishou.py`：快手平台报表和执行入口。
- `wechat_video.py`：微信视频号平台报表和执行入口。

### `prompts/`

- `__init__.py`：Prompt 包初始化。

#### `prompts/channels/douyin/`

- `click_analyst_lobster.md`：抖音点击分析 Prompt。
- `conversion_analyst_lobster.md`：抖音转化分析 Prompt。
- `budget_analyst_lobster.md`：抖音预算分析 Prompt。
- `creative_analyst_lobster.md`：抖音素材分析 Prompt。
- `audience_analyst_lobster.md`：抖音人群分析 Prompt。
- `impression_analyst_lobster.md`：抖音展现分析 Prompt。
- `schedule_analyst_lobster.md`：抖音时段分析 Prompt。
- `structure_analyst_lobster.md`：抖音结构分析 Prompt。
- `anomaly_analyst_lobster.md`：抖音异常分析 Prompt。
- `operation_lobster.md`：抖音操作 Prompt。
- `summary_lobster.md`：抖音汇总 Prompt。

#### `prompts/channels/kuaishou/`

- `audience_analyst_lobster.md`：快手人群分析 Prompt。
- `budget_analyst_lobster.md`：快手预算分析 Prompt。
- `creative_analyst_lobster.md`：快手素材分析 Prompt。
- `operation_lobster.md`：快手操作 Prompt。
- `summary_lobster.md`：快手汇总 Prompt。

#### `prompts/channels/wechat_video/`

- `audience_analyst_lobster.md`：视频号人群分析 Prompt。
- `budget_analyst_lobster.md`：视频号预算分析 Prompt。
- `content_analyst_lobster.md`：视频号内容分析 Prompt。
- `operation_lobster.md`：视频号操作 Prompt。
- `summary_lobster.md`：视频号汇总 Prompt。

### `tools/`

- `__init__.py`：工具包初始化。
- `marketing.py`：营销数据 mock 工具和平台数据示例。

### `transports/`

- `__init__.py`：传输包初始化。
- `base.py`：传输器基类。
- `feishu.py`：飞书回传。
- `wecom.py`：企业微信回传。

## 项目里最常改的地方

- 改接口：`api/`
- 改微信/飞书接入：`connectors/`
- 改总流程：`core/runtime.py`、`core/langgraph_flow.py`、`orchestrators/global_lobster.py`
- 改权限和身份：`core/identity.py`、`core/stores/relations/`
- 改数据库表：`core/stores/tables/`
- 改分析读模型：`analytics/`
- 改 CDC 同步：`services/cdc_sync/`
- 改平台接口：`platforms/`
- 改分析提示词：`prompts/`
- 改结果回发：`transports/`
- 改日志和配置：`core/logging.py`、`core/settings.py`
