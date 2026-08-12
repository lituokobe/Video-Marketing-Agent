# Flink Job Contracts

这份文档定义实时流计算作业的输入输出边界。

## 当前建议的 Job

- `data_cleanse`
  - 输入：`platform.callback`、`cdc.events`
  - 输出：`ad.impressions`、`ad.clicks`、`ad.conversions`
- `realtime_aggregation`
  - 输入：`ad.impressions`、`ad.clicks`、`ad.conversions`
  - 输出：`analytics.realtime_rollup`
- `anomaly_detector`
  - 输入：`analytics.realtime_rollup`
  - 输出：`alerts.realtime`
- `feature_compute`
  - 输入：`analytics.realtime_rollup`
  - 输出：`features.online`

## 目标

- 支撑 15 分钟自检
- 支撑实时预警
- 支撑生命周期阶段变化识别

