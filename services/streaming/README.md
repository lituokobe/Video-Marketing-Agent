# Streaming Service

这个目录预留给 **Flink 实时流计算**。

## 作用

- 消费 Kafka 上的实时广告事件。
- 做 15 分钟自检、实时聚合、异常检测、生命周期阶段变化。
- 把实时结果回写到 ClickHouse 或告警通道。

## 推荐链路

```text
MySQL binlog / 平台回调
  -> Debezium / Canal / Kafka
  -> Flink
  -> ClickHouse / Redis / 告警
```

## 对应到当前项目

- `core/campaigns.py`：已经生成 `self_check_plan` 和生命周期上下文。
- `core/scheduler.py`：已经生成 15 分钟自检窗口。
- `channels/base.py`：分析龙虾已经能消费自检上下文。

## 后续接入点

- `services/streaming/flink_jobs.json`：实时任务清单。
- `services/streaming/flink_job_contracts.md`：每个 Flink Job 的输入输出契约。
- `services/streaming/` 下的启动器：后面可做 Flink Job 提交配置生成器。

