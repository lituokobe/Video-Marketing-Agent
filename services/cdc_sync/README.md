# CDC Sync Service

这个目录是 **MySQL -> Kafka -> ClickHouse** 的独立同步服务入口。

## 作用

- 消费 MySQL CDC 变更事件。
- 把业务库里的增删改自动同步到 ClickHouse 分析库。
- 只做同步，不参与主业务请求处理。

## 推荐链路

```text
MySQL binlog
  -> Debezium / Canal
  -> Kafka
  -> services/cdc_sync/sync_worker.py
  -> ClickHouse
```

## 启动方式

同步服务建议和主业务服务分开跑。

### 1. 准备环境变量

在项目根目录 `.env` 里补齐这些配置：

```env
LOBSTER_CDC_ENABLED=true
LOBSTER_CDC_BACKEND=kafka
LOBSTER_CDC_KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:9092
LOBSTER_CDC_KAFKA_TOPIC_PREFIX=lobster_

LOBSTER_ANALYTICS_ENABLED=true
LOBSTER_ANALYTICS_DRIVER=clickhouse
LOBSTER_ANALYTICS_HTTP_SCHEME=http
LOBSTER_ANALYTICS_HOST=127.0.0.1
LOBSTER_ANALYTICS_PORT=8123
LOBSTER_ANALYTICS_DB_NAME=lobster_analytics
```

### 2. 启动主业务服务

主服务继续按正常方式启动，例如：

```powershell
python -m uvicorn lobster_orchestrator.app:app --host 0.0.0.0 --port 8000 --reload
```

### 3. 单独启动 CDC worker

同步 worker 现在已经有独立入口，建议这样启动：

```powershell
python D:\php\lobster-orchestrator\services\cdc_sync\sync_worker.py
```

如果你还没接 Kafka，先用 stdin 模式验证解析链路：

```powershell
$env:LOBSTER_CDC_MODE="stdin"
Get-Content .\sample_cdc_event.json | python D:\php\lobster-orchestrator\services\cdc_sync\sync_worker.py
```

如果要真正消费 Kafka，再补：

- `LOBSTER_CDC_KAFKA_BOOTSTRAP_SERVERS`
- `LOBSTER_CDC_KAFKA_TOPICS`
- Kafka 相关 Python 依赖已包含在项目启动依赖里，直接 `pip install -e .` 即可

### 4. 自动同步行为

当前 worker 默认按“同名表、同字段”直接写入 ClickHouse：

- `insert / create / read / update`：写 `after` 快照
- `delete`：写 `before` 快照
- table 名来自 CDC 事件里的 `source.table`

如果 ClickHouse 目标表不是版本表或软删表，那么 delete 语义会表现为“保留删除前快照”，这属于 append-only 同步方式。

然后把它做成 systemd / Windows 服务常驻运行。

## 当前状态

- `sync_worker.py` 现在已经有独立入口。
- 主项目已经预留好了 ClickHouse 读层。
- 真正跑 Kafka 同步时，还需要 Kafka broker / topic / connector 配置。
- 现在已经可以把 Kafka 里的事件按同名表写进 ClickHouse。

## 后续接入点

- `services/cdc_sync/sync_worker.py`
- ClickHouse 表建议与 MySQL 业务表同名，或者建立一层映射表
- 变更事件建议包含 `table / op / before / after / ts_ms`
- Kafka topic 建议通过 `LOBSTER_CDC_KAFKA_TOPICS` 配置，支持逗号分隔多个 topic


cd D:\php\lobster-orchestrator
.\.venv\Scripts\activate
python .\services\cdc_sync\sync_worker.py
