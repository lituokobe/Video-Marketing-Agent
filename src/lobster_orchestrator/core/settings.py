from __future__ import annotations

import configparser
from pathlib import Path
from typing import Any
import json
import os

from pydantic import BaseModel, Field


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "config"
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"
DEFAULT_CONFIG_PATH = DEFAULT_CONFIG_DIR / "wechat_official.json"
DEFAULT_CONFIG_EXAMPLE_PATH = DEFAULT_CONFIG_DIR / "wechat_official.example.json"
DEFAULT_APP_CONFIG_PATH = DEFAULT_CONFIG_DIR / "application.ini"
DEFAULT_MEMORY_DB_PATH = DEFAULT_DATA_DIR / "lobster_memory.sqlite3"
DEFAULT_IDENTITY_DB_PATH = DEFAULT_DATA_DIR / "lobster_identity.sqlite3"
DEFAULT_LOG_PATH = DEFAULT_DATA_DIR / "lobster.log"
DEFAULT_CHECKPOINT_PATH = DEFAULT_DATA_DIR / "checkpoints" / "langgraph_checkpoints.json"
DEFAULT_SANDBOX_DIR = DEFAULT_DATA_DIR / "sandboxes"
DEFAULT_INTENT_CATALOG_PATH = DEFAULT_CONFIG_DIR / "intent_catalog.json"
DEFAULT_CAMPAIGN_POLICY_PATH = DEFAULT_CONFIG_DIR / "campaign_policy.json"
DEFAULT_CLICKHOUSE_HTTP_SCHEME = "http"
DEFAULT_CLICKHOUSE_HOST = "127.0.0.1"
DEFAULT_CLICKHOUSE_PORT = 8123
DEFAULT_CLICKHOUSE_DATABASE = "lobster_analytics"


class WeChatOfficialSettings(BaseModel):
    enabled: bool = True
    callback_path: str = "/webhooks/wechat/official"
    public_base_url: str = ""
    token: str = "change-me"
    app_id: str = ""
    wechat_id: str = ""
    original_id: str = ""
    encoding_aes_key: str = ""
    message_mode: str = "plain"
    default_requested_by: str = "wechat_user"
    default_channels: list[str] = Field(default_factory=list)
    require_approval: bool = True

    @property
    def normalized_callback_path(self) -> str:
        path = self.callback_path.strip() or "/webhooks/wechat/official"
        if not path.startswith("/"):
            path = f"/{path}"
        return path.rstrip("/") or "/"

    @property
    def callback_url(self) -> str:
        base = self.public_base_url.strip().rstrip("/")
        path = self.normalized_callback_path
        return f"{base}{path}" if base else path


class LobsterSettings(BaseModel):
    wechat_official: WeChatOfficialSettings = Field(default_factory=WeChatOfficialSettings)
    sandbox_enabled: bool = True
    sandbox_dir: str = str(DEFAULT_SANDBOX_DIR)


class DatabaseSettings(BaseModel):
    driver: str = "mysql"
    hostname: str = "127.0.0.1"
    port: int = 3306
    database: str = "ai-tg"
    username: str = "root"
    password: str = ""
    charset: str = "utf8mb4"
    driver_options: dict[str, str] = Field(default_factory=dict)
    echo_sql: bool = True
    table_prefix: str = ""
    config_path: str = ""


class AnalyticsSettings(BaseModel):
    driver: str = "clickhouse"
    enabled: bool = True
    http_scheme: str = DEFAULT_CLICKHOUSE_HTTP_SCHEME
    hostname: str = DEFAULT_CLICKHOUSE_HOST
    port: int = DEFAULT_CLICKHOUSE_PORT
    database: str = DEFAULT_CLICKHOUSE_DATABASE
    username: str = "default"
    password: str = ""
    query_timeout_seconds: int = 10
    max_rows: int = 200
    table_prefix: str = ""
    config_path: str = ""


def _load_json_file(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Invalid settings payload in {path}")
    return payload


def _load_dotenv_file(path: Path) -> None:
    if not path.exists():
        return
    with path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export ") :].strip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            if not key:
                continue
            value = value.strip()
            if len(value) >= 2 and ((value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'"))):
                value = value[1:-1]
            if not os.getenv(key):
                os.environ[key] = value


_load_dotenv_file(DEFAULT_ENV_PATH)


def _load_ini_file(path: Path) -> dict[str, str]:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    with path.open("r", encoding="utf-8") as handle:
        parser.read_file(handle)
    payload: dict[str, str] = {}
    for section in parser.sections():
        for key, value in parser.items(section):
            payload[f"{section}.{key}"] = value
            payload[key] = value
    return payload


def _ini_lookup(payload: dict[str, str], *keys: str, default: str = "") -> str:
    for key in keys:
        value = payload.get(key)
        if value is None:
            continue
        text = str(value).strip().strip('"').strip("'")
        if text:
            return text
    return default


def _coerce_settings_payload(payload: dict[str, Any]) -> LobsterSettings:
    if "wechat_official" in payload:
        return LobsterSettings.model_validate(payload)
    return LobsterSettings(wechat_official=WeChatOfficialSettings.model_validate(payload))


def _coerce_database_settings(payload: dict[str, Any], config_path: Path | None = None) -> DatabaseSettings:
    source = payload if isinstance(payload, dict) else {}
    driver_options: dict[str, str] = {}
    for key, value in source.items():
        if key.startswith("resources.database.params.driver_options."):
            option_key = key.rsplit(".", 1)[-1]
            driver_options[option_key] = str(value)

    driver = _ini_lookup(
        source,
        "resources.database.params.driver",
        "database.driver",
        "driver",
        default="mysql",
    )
    hostname = _ini_lookup(
        source,
        "resources.database.params.hostname",
        "resources.database.params.host",
        "database.hostname",
        "database.host",
        "hostname",
        "host",
        default="127.0.0.1",
    )
    port_text = _ini_lookup(
        source,
        "resources.database.params.port",
        "database.port",
        "port",
        default="3306",
    )
    database = _ini_lookup(
        source,
        "resources.database.params.database",
        "database.database",
        "database.name",
        "database",
        default="lobster",
    )
    username = _ini_lookup(
        source,
        "resources.database.params.username",
        "database.username",
        "username",
        default="root",
    )
    password = _ini_lookup(
        source,
        "resources.database.params.password",
        "database.password",
        "password",
        default="",
    )
    charset = _ini_lookup(
        source,
        "resources.database.params.charset",
        "database.charset",
        "charset",
        default="utf8mb4",
    )
    echo_sql_text = _ini_lookup(
        source,
        "resources.database.params.echo_sql",
        "database.echo_sql",
        "echo_sql",
        default="true",
    ).lower()
    table_prefix = _ini_lookup(
        source,
        "resources.database.params.table_prefix",
        "database.table_prefix",
        "table_prefix",
        default="",
    )
    return DatabaseSettings(
        driver=driver,
        hostname=hostname,
        port=int(port_text or 3306),
        database=database,
        username=username,
        password=password,
        charset=charset,
        driver_options=driver_options,
        echo_sql=echo_sql_text not in {"0", "false", "no", "off"},
        table_prefix=table_prefix,
        config_path=str(config_path or ""),
    )


def _coerce_analytics_settings(payload: dict[str, Any], config_path: Path | None = None) -> AnalyticsSettings:
    source = payload if isinstance(payload, dict) else {}
    driver = _ini_lookup(
        source,
        "resources.analytics.params.driver",
        "analytics.driver",
        "driver",
        default="clickhouse",
    )
    enabled_text = _ini_lookup(
        source,
        "resources.analytics.params.enabled",
        "analytics.enabled",
        "enabled",
        default="true",
    ).lower()
    http_scheme = _ini_lookup(
        source,
        "resources.analytics.params.http_scheme",
        "analytics.http_scheme",
        "http_scheme",
        default=DEFAULT_CLICKHOUSE_HTTP_SCHEME,
    )
    hostname = _ini_lookup(
        source,
        "resources.analytics.params.hostname",
        "resources.analytics.params.host",
        "analytics.hostname",
        "analytics.host",
        "hostname",
        "host",
        default=DEFAULT_CLICKHOUSE_HOST,
    )
    port_text = _ini_lookup(
        source,
        "resources.analytics.params.port",
        "analytics.port",
        "port",
        default=str(DEFAULT_CLICKHOUSE_PORT),
    )
    database = _ini_lookup(
        source,
        "resources.analytics.params.database",
        "analytics.database",
        "database",
        default=DEFAULT_CLICKHOUSE_DATABASE,
    )
    username = _ini_lookup(
        source,
        "resources.analytics.params.username",
        "analytics.username",
        "username",
        default="default",
    )
    password = _ini_lookup(
        source,
        "resources.analytics.params.password",
        "analytics.password",
        "password",
        default="",
    )
    timeout_text = _ini_lookup(
        source,
        "resources.analytics.params.query_timeout_seconds",
        "analytics.query_timeout_seconds",
        "query_timeout_seconds",
        default="10",
    )
    max_rows_text = _ini_lookup(
        source,
        "resources.analytics.params.max_rows",
        "analytics.max_rows",
        "max_rows",
        default="200",
    )
    table_prefix = _ini_lookup(
        source,
        "resources.analytics.params.table_prefix",
        "analytics.table_prefix",
        "table_prefix",
        default="",
    )
    return AnalyticsSettings(
        driver=driver,
        enabled=enabled_text not in {"0", "false", "no", "off"},
        http_scheme=http_scheme,
        hostname=hostname,
        port=int(port_text or DEFAULT_CLICKHOUSE_PORT),
        database=database,
        username=username,
        password=password,
        query_timeout_seconds=int(timeout_text or 10),
        max_rows=int(max_rows_text or 200),
        table_prefix=table_prefix,
        config_path=str(config_path or ""),
    )


def get_settings() -> LobsterSettings:
    config_path = Path(os.getenv("LOBSTER_CONFIG_PATH", str(DEFAULT_CONFIG_PATH))).expanduser()
    payload: dict[str, Any] = {}
    if config_path.exists():
        payload = _load_json_file(config_path)
    elif DEFAULT_CONFIG_EXAMPLE_PATH.exists():
        payload = _load_json_file(DEFAULT_CONFIG_EXAMPLE_PATH)
    return _coerce_settings_payload(payload)


def get_wechat_official_settings() -> WeChatOfficialSettings:
    return get_settings().wechat_official


def get_intent_catalog_path() -> Path:
    return Path(os.getenv("LOBSTER_INTENT_CATALOG_PATH", str(DEFAULT_INTENT_CATALOG_PATH))).expanduser()


def get_campaign_policy_path() -> Path:
    return Path(os.getenv("LOBSTER_CAMPAIGN_POLICY_PATH", str(DEFAULT_CAMPAIGN_POLICY_PATH))).expanduser()


def get_sandbox_enabled() -> bool:
    return os.getenv("LOBSTER_SANDBOX_ENABLED", "true").lower() not in {"0", "false", "no", "off"}


def get_sandbox_dir() -> Path:
    return Path(os.getenv("LOBSTER_SANDBOX_DIR", str(DEFAULT_SANDBOX_DIR))).expanduser()


def get_database_settings() -> DatabaseSettings:
    env_payload: dict[str, Any] = {
        "resources.database.params.driver": os.getenv("LOBSTER_DB_DRIVER", "mysql"),
        "resources.database.params.hostname": os.getenv("LOBSTER_DB_HOST", "127.0.0.1"),
        "resources.database.params.port": os.getenv("LOBSTER_DB_PORT", "3306"),
        "resources.database.params.database": os.getenv("LOBSTER_DB_NAME", "lobster"),
        "resources.database.params.username": os.getenv("LOBSTER_DB_USER", "root"),
        "resources.database.params.password": os.getenv("LOBSTER_DB_PASSWORD", ""),
        "resources.database.params.charset": os.getenv("LOBSTER_DB_CHARSET", "utf8mb4"),
        "resources.database.params.echo_sql": os.getenv("LOBSTER_DB_ECHO_SQL", "true"),
        "resources.database.params.table_prefix": os.getenv("LOBSTER_DB_TABLE_PREFIX", ""),
    }
    return _coerce_database_settings(env_payload, config_path=None)


def get_analytics_settings() -> AnalyticsSettings:
    env_payload: dict[str, Any] = {
        "resources.analytics.params.driver": os.getenv("LOBSTER_ANALYTICS_DRIVER", "clickhouse"),
        "resources.analytics.params.enabled": os.getenv("LOBSTER_ANALYTICS_ENABLED", "true"),
        "resources.analytics.params.http_scheme": os.getenv("LOBSTER_ANALYTICS_HTTP_SCHEME", DEFAULT_CLICKHOUSE_HTTP_SCHEME),
        "resources.analytics.params.hostname": os.getenv("LOBSTER_ANALYTICS_HOST", DEFAULT_CLICKHOUSE_HOST),
        "resources.analytics.params.port": os.getenv("LOBSTER_ANALYTICS_PORT", str(DEFAULT_CLICKHOUSE_PORT)),
        "resources.analytics.params.database": os.getenv("LOBSTER_ANALYTICS_DB_NAME", DEFAULT_CLICKHOUSE_DATABASE),
        "resources.analytics.params.username": os.getenv("LOBSTER_ANALYTICS_USER", "default"),
        "resources.analytics.params.password": os.getenv("LOBSTER_ANALYTICS_PASSWORD", ""),
        "resources.analytics.params.query_timeout_seconds": os.getenv("LOBSTER_ANALYTICS_QUERY_TIMEOUT_SECONDS", "10"),
        "resources.analytics.params.max_rows": os.getenv("LOBSTER_ANALYTICS_MAX_ROWS", "200"),
        "resources.analytics.params.table_prefix": os.getenv("LOBSTER_ANALYTICS_TABLE_PREFIX", ""),
    }
    return _coerce_analytics_settings(env_payload, config_path=None)


def get_checkpoint_path() -> Path:
    return Path(os.getenv("LOBSTER_CHECKPOINT_PATH", str(DEFAULT_CHECKPOINT_PATH))).expanduser()


def get_intent_catalog_path() -> Path:
    return Path(os.getenv("LOBSTER_INTENT_CATALOG_PATH", str(DEFAULT_INTENT_CATALOG_PATH))).expanduser()
