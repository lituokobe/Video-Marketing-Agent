# 当前项目与《会展AI投流策略中台_技术开发规范_V2》对照

这份文档只记录三件事：

- 已经实现了什么
- 已经预留了什么骨架
- 按规范还差什么

## 1. 已经实现的部分

- 顶层意图路由：`src/lobster_orchestrator/core/intent_router.py`
- LangGraph 编排：`src/lobster_orchestrator/core/langgraph_flow.py`
- 按 `user_id` 的历史记忆与审批链：`src/lobster_orchestrator/core/memory.py`、`src/lobster_orchestrator/core/approval.py`
- MySQL 写库 + ClickHouse 读库：`src/lobster_orchestrator/core/stores/relations/*`、`src/lobster_orchestrator/analytics/clickhouse_store.py`
- CDC 同步骨架：`services/cdc_sync/`
- 15 分钟自检上下文：`src/lobster_orchestrator/core/campaigns.py`、`src/lobster_orchestrator/core/scheduler.py`
- 零点自我进化上下文：`src/lobster_orchestrator/core/campaigns.py`、`src/lobster_orchestrator/core/scheduler.py`
- 城市 / 展会 / 平台多层汇总：`src/lobster_orchestrator/channels/base.py`、`src/lobster_orchestrator/orchestrators/global_lobster.py`
- 规则引擎 JSON 化：`src/lobster_orchestrator/core/rulesets/*`
- 沙箱预跑：`src/lobster_orchestrator/core/sandbox.py`

## 2. 已预留骨架的部分

### Flink 实时流计算

已经预留：

- `services/streaming/README.md`
- `services/streaming/flink_jobs.json`
- `services/streaming/flink_job_contracts.md`

当前状态：

- 有实时流计算的目录、任务清单和输入输出契约。
- 还没有真正可运行的 Flink Job 提交器、集群运维脚本和运行时。
- 15 分钟自检已经生成结构化上下文，但真正的实时执行仍要接 Flink。

### Spark 离线批计算

已经预留：

- `services/batch/README.md`
- `services/batch/spark_jobs.json`
- `services/batch/spark_job_contracts.md`

当前状态：

- 有离线批计算的目录、任务清单和输入输出契约。
- 还没有真正可运行的 Spark 作业调度器、提交器和批处理运行时。
- 零点自我进化已经生成结构化上下文，但真正的离线执行仍要接 Spark。

### CDC 同步服务

已经预留：

- `services/cdc_sync/README.md`
- `services/cdc_sync/sync_worker.py`

当前状态：

- 已经定义了 MySQL -> Kafka -> ClickHouse 的同步链路。
- 还没有真正把 Debezium / Canal 的 Kafka 事件消费逻辑补完整。

## 3. 规范里还差的部分

- OpenAPI / JSON Schema 契约目录
- 统一的 API Mock Server
- 真正的 Flink 运行时与 Job 提交器
- 真正的 Spark 运行时与批作业调度器
- Feature Store（如 Feast）落地
- MinIO 对象存储接入
- 隐私计算 / 脱敏计算模块
- Redis 在线特征缓存与更完整的特征工程链路
- K8s 部署清单、Helm / Compose 一类的运维脚本
- 真实 CDC 消费器和字段映射
- 15 分钟自检和零点自我进化的独立执行器

## 4. 规范里的技术，在当前项目里的定位

- **Kafka**：已经作为 CDC 与未来实时流的总线预留。
- **Flink**：建议承接实时 ETL、15 分钟自检、异常检测、在线特征更新。
- **Spark**：建议承接日结、历史重算、零点自我进化摘要、跨展会汇总。

## 5. 建议的补齐顺序

1. 先补 Flink / Spark 的实际运行时和提交器
2. 再补 OpenAPI / JSON Schema 契约目录
3. 再补 Feature Store / MinIO / 隐私计算
4. 最后补 K8s、监控告警和发布脚本

