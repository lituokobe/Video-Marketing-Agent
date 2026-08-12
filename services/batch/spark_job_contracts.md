# Spark Job Contracts

这份文档定义离线批计算作业的输入输出边界。

## 当前建议的 Job

- `daily_aggregation`
  - 输入：`clickhouse.raw_events`
  - 输出：`clickhouse.daily_rollup`
- `midnight_learning`
  - 输入：`clickhouse.daily_rollup`、`clickhouse.rollup_snapshots`
  - 输出：`clickhouse.learning_digest`
- `historical_recompute`
  - 输入：`clickhouse.raw_events`
  - 输出：`clickhouse.recomputed_rollup`
- `event_rollup_summary`
  - 输入：`clickhouse.campaign_rollup_snapshots`
  - 输出：`clickhouse.event_summary`

## 目标

- 支撑零点自我进化摘要
- 支撑日结 / 周结 / 月结
- 支撑历史重算和跨展会汇总

