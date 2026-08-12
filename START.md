# Lobster Orchestrator 启动说明

## 1. 准备环境

先确认本机有 `Python 3.11+`。

进入项目目录：

```powershell
cd D:\php\lobster-orchestrator
```

## 2. 创建虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -e .
 python -m uvicorn lobster_orchestrator.app:app --host 0.0.0.0 --port 9999 --reload
```

如果看到命令行前面出现 `(.venv)`，说明激活成功。

## 3. 安装依赖

```powershell
pip install -e .[dev]
pip install -e .[dev] --timeout 120 --retries 10
```

如果你只是先跑服务，不跑测试，也可以只装基础依赖：

```powershell
pip install -e .
pip install -e . --timeout 120 --retries 10
```

基础依赖里已经包含 `langgraph`。如果启动日志还提示 “LangGraph 不可用”，通常是当前运行的 Python 环境没有重新安装依赖，先在同一个虚拟环境里重新执行一次安装，再重启服务。
LangGraph 的 checkpoint 默认写到项目内的 `data/checkpoints/langgraph_checkpoints.json`。审批节点现在是图内 `interrupt/resume`，不是单纯的外部轮询。

## 4. 启动服务

默认使用 mock AI，直接可跑：

```powershell

python -m uvicorn lobster_orchestrator.app:app --reload
```

服务启动后访问：

- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/topology`
- `http://127.0.0.1:8000/docs`
- `http://127.0.0.1:8000/memory/{user_id}` 可以查看某个用户自己的历史和待审批记录
- `http://127.0.0.1:8000/access/users/{user_id}` 可以查看这个用户的平台和动作权限
- `http://127.0.0.1:8000/access/identity/{platform}/{external_user_id}` 可以查看 openid / userid 绑定关系
- 数据库配置直接写在项目根目录 `.env` 里，字段是 `LOBSTER_DB_DRIVER`、`LOBSTER_DB_HOST`、`LOBSTER_DB_PORT`、`LOBSTER_DB_NAME`、`LOBSTER_DB_USER`、`LOBSTER_DB_PASSWORD`
- 日志默认写到 `LOBSTER_LOG_PATH` 指向的目录里，文件名按天生成，格式是 `YYYYMMDD.log`
- 公众号回调默认走 `config/wechat_official.json` 里的 `callback_path`，例如 `https://你的frp地址/webhooks/wechat/official`

如果你要本地联调微信公众号，先把 `config/wechat_official.json` 里的这些值改掉：

- `public_base_url`：你的 FRP 外网地址
- `callback_path`：公众号后台填写的回调路径
- `token`：公众号后台和代码里要一致
- `app_id` / `wechat_id`：公众号信息标识
- `LOBSTER_MEMORY_DB_PATH`：如果你想把用户历史放到别的位置，可以在 `.env` 里改这个路径
- `LOBSTER_IDENTITY_DB_PATH`：如果你想把 openid 映射和权限放到别的位置，可以在 `.env` 里改这个路径
- `LOBSTER_DB_DRIVER` / `LOBSTER_DB_HOST` / `LOBSTER_DB_PORT` / `LOBSTER_DB_NAME` / `LOBSTER_DB_USER` / `LOBSTER_DB_PASSWORD`：数据库连接配置，直接写 `.env` 就行

注意：公众号后台的服务器地址最好走标准 `80` 或 `443` 端口。像 `http://43.153.174.18:18888/...` 这种带非标准端口的地址，微信通常会直接判定验证失败。

## 5. 发一条命令测试

```powershell
$body = @{
  text = "分析最近三天投放并准备优化"
  requested_by = "boss"
  user_id = "boss-001"
  channels = @("douyin")
  require_approval = $true
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/commands" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

## 6. 审批后执行

上一步返回里会有 `approval_request.request_id`，然后执行审批：

```powershell
$requestId = "替换成上一步返回的request_id"

$approveBody = @{
  approved_by = "boss"
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/approvals/$requestId/approve" `
  -Method Post `
  -ContentType "application/json" `
  -Body $approveBody
```

## 7. 命令行模式

也可以直接命令行执行一次，或者进入交互输入模式：

```powershell
$env:PYTHONPATH="D:\php\lobster-orchestrator\src"
python -m lobster_orchestrator.cli "分析抖音点击和转化并准备优化" --requested-by boss --channels douyin
```

如果你想先打开命令行，再手输指令：

```powershell
$env:PYTHONPATH="D:\php\lobster-orchestrator\src"
python -m lobster_orchestrator.cli --interactive --requested-by boss --channels douyin
```

如果你想不经过审批，直接执行动作，可以再加 `--no-approval`：

```powershell
$env:PYTHONPATH="D:\php\lobster-orchestrator\src"
python -m lobster_orchestrator.cli --interactive --requested-by boss --channels douyin --no-approval
```

## 8. 切真实 AI

如果你要接真实模型，改成：

```powershell
$env:LOBSTER_AI_PROVIDER="openai"
$env:LOBSTER_OPENAI_BASE_URL="https://api.openai.com/v1"
$env:LOBSTER_OPENAI_MODEL="gpt-4.1-mini"
$env:LOBSTER_OPENAI_API_KEY="你的key"
```

如果真实模型请求失败，系统会自动回退到 mock 规则引擎。

## 9. 常见问题

- 如果 `uvicorn` 找不到，就改用 `python -m uvicorn lobster_orchestrator.app:app --reload`
- 如果导入失败，先确认已经激活 `.venv`
- 如果命令行中文参数乱码，建议用 PowerShell 7 或确保终端编码正常

本地 MySQL + ClickHouse + Kafka + CDC

先起 MySQL
再起 ClickHouse
再起 Kafka
再起 Debezium / Canal
最后起 cdc_sync worker
再起主项目

Linux 常见：/etc/my.cnf、/etc/mysql/my.cnf
Windows 常见：my.ini

[mysqld]
server_id=1
log_bin=mysql-bin
binlog_format=ROW
binlog_row_image=FULL
expire_logs_days=7

sudo systemctl restart mysql
# 或
sudo systemctl restart mysqld

进 MySQL 执行：

SHOW VARIABLES LIKE 'log_bin';
SHOW VARIABLES LIKE 'binlog_format';
SHOW VARIABLES LIKE 'server_id';
SHOW BINARY LOGS;


你要看到：

log_bin = ON
binlog_format = ROW
server_id 不是 0
SHOW BINARY LOGS 能列出 binlog 文件



$env:JAVA_HOME="D:\JDK"  
$env:Path="$env:JAVA_HOME\bin;$env:Path" 
kafka  启动 ：.\bin\windows\kafka-server-start.bat .\config\server.properties

Debezium启动：.\bin\windows\connect-standalone.bat .\config\connect-standalone.properties


kafka 创建topic .\bin\windows\kafka-topics.bat --create --topic lobster_os_user --bootstrap-server localhost:9092 --partitions 1 --replication-factor 1

.\bin\windows\kafka-topics.bat --list --bootstrap-server localhost:9092   验证topic