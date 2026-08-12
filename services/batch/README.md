# Batch Service

这个目录预留给 **Spark 离线批计算**。

## 作用

- 每日凌晨做 T+1 汇总、日结、周结、月结。
- 做历史重算、自学习摘要、跨城市/跨展会的大范围分析。
- 为第二天的规则、模型和汇总层提供离线结果。

## 推荐链路

```text
ClickHouse 历史明细
  -> Spark
  -> 日结 / 周结 / 月结 / 历史重算
  -> ClickHouse 汇总表 / MySQL 结果表
```

## 对应到当前项目

- `core/campaigns.py`：已经生成 `daily_rollup` 和 `midnight_learning` 上下文。
- `core/scheduler.py`：已经生成零点汇总窗口。
- `orchestrators/global_lobster.py`：已经会产出展会 / 平台 / 城市多层汇总。

## 后续接入点

- `services/batch/spark_jobs.json`：离线任务清单。
- `services/batch/spark_job_contracts.md`：每个 Spark Job 的输入输出契约。
- `services/batch/` 下的启动器：后面可做 Spark Job 提交流程生成器。

