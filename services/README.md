# Services

这里放独立于主 Web 服务之外的后台任务与数据管道。

## 目录

- `cdc_sync/`：MySQL binlog -> Kafka -> ClickHouse 的同步服务。
- `streaming/`：实时流计算服务骨架，未来对接 Flink。
- `batch/`：离线批计算服务骨架，未来对接 Spark。

