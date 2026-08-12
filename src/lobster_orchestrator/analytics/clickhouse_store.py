from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.settings import AnalyticsSettings, get_analytics_settings
from lobster_orchestrator.core.stores.table_utils import json_loads, table_name


logger = get_logger(__name__)


def _escape_sql_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "''")


def _quote_sql_text(value: str) -> str:
    return f"'{_escape_sql_text(value)}'"


def _safe_limit(value: int, default: int = 20) -> int:
    try:
        return max(1, min(int(value), 1000))
    except (TypeError, ValueError):
        return default


def _load_row_json(row: dict[str, Any], json_field: str) -> dict[str, Any]:
    payload = dict(json_loads(row.get(json_field), {}))
    payload.update(dict(row))
    return payload


@dataclass(slots=True)
class ClickHouseAnalyticsStore:
    settings: AnalyticsSettings

    def __init__(self, settings: AnalyticsSettings | None = None) -> None:
        self.settings = settings or get_analytics_settings()

    @property
    def enabled(self) -> bool:
        return bool(self.settings.enabled) and str(self.settings.driver).lower() == "clickhouse"

    @property
    def base_url(self) -> str:
        return (
            f"{self.settings.http_scheme.strip().rstrip('://')}://"
            f"{self.settings.hostname.strip()}:{self.settings.port}"
        )

    def _request(self, sql: str) -> str:
        if not self.enabled:
            raise RuntimeError("ClickHouse analytics is disabled")
        endpoint = f"{self.base_url}/?database={quote(self.settings.database)}"
        headers = {"Content-Type": "text/plain; charset=utf-8"}
        if self.settings.username:
            headers["X-ClickHouse-User"] = self.settings.username
        if self.settings.password:
            headers["X-ClickHouse-Key"] = self.settings.password
        request = Request(
            endpoint,
            data=sql.encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urlopen(request, timeout=self.settings.query_timeout_seconds) as response:
            body = response.read().decode("utf-8")
        return body

    def query_rows(self, sql: str) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        statement = sql.strip().rstrip(";")
        if "format " not in statement.lower():
            statement = f"{statement} FORMAT JSONEachRow"
        body = self._request(statement)
        rows: list[dict[str, Any]] = []
        for line in body.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                logger.warning("ClickHouse 返回非 JSONEachRow 内容，已跳过 line=%s", line[:120])
        return rows

    def _query_table_rows(
        self,
        table: str,
        *,
        columns: str,
        where_clauses: list[str] | None = None,
        order_by: str = "updated_at DESC",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        clauses = [clause for clause in (where_clauses or []) if clause]
        where_sql = " AND ".join(clauses) if clauses else "1 = 1"
        sql = (
            f"SELECT {columns} FROM `{table}` "
            f"WHERE {where_sql} ORDER BY {order_by} LIMIT {_safe_limit(limit)}"
        )
        return self.query_rows(sql)

    def get_recent_messages(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        table = table_name("messages", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="role, content, metadata_json, created_at, user_id",
            where_clauses=[f"user_id = {_quote_sql_text(user_id)}"],
            order_by="id DESC",
            limit=limit,
        )
        return [
            {
                "role": row.get("role", ""),
                "content": row.get("content", ""),
                "metadata": dict(json_loads(row.get("metadata_json"), {})),
                "created_at": row.get("created_at", ""),
                "user_id": row.get("user_id", user_id),
            }
            for row in rows
        ]

    def get_pending_plan(self, request_id: str) -> dict[str, Any] | None:
        table = table_name("pending_plans", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="request_id, user_id, plan_json, created_at, updated_at",
            where_clauses=[f"request_id = {_quote_sql_text(request_id)}"],
            limit=1,
        )
        if not rows:
            return None
        return _load_row_json(rows[0], "plan_json")

    def list_recent_plans(self, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
        table = table_name("pending_plans", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="request_id, user_id, plan_json, created_at, updated_at",
            where_clauses=[f"user_id = {_quote_sql_text(user_id)}"],
            limit=limit,
        )
        return [_load_row_json(row, "plan_json") for row in rows]

    def get_approval_request(self, request_id: str) -> dict[str, Any] | None:
        table = table_name("approval_requests", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="request_id, user_id, plan_id, request_json, plan_json, status, requested_by, summary, created_at, updated_at",
            where_clauses=[f"request_id = {_quote_sql_text(request_id)}"],
            limit=1,
        )
        if not rows:
            return None
        return _load_row_json(rows[0], "request_json")

    def list_pending_approvals(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        table = table_name("approval_requests", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="request_id, user_id, plan_id, request_json, plan_json, status, requested_by, summary, created_at, updated_at",
            where_clauses=[
                f"user_id = {_quote_sql_text(user_id)}",
                "status = 'pending'",
            ],
            limit=limit,
        )
        return [_load_row_json(row, "request_json") for row in rows]

    def get_execution_receipt(self, request_id: str) -> dict[str, Any] | None:
        table = table_name("execution_receipts", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="request_id, user_id, executed_by, receipt_json, created_at, updated_at",
            where_clauses=[f"request_id = {_quote_sql_text(request_id)}"],
            limit=1,
        )
        if not rows:
            return None
        return _load_row_json(rows[0], "receipt_json")

    def list_recent_execution_receipts(self, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
        table = table_name("execution_receipts", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="request_id, user_id, executed_by, receipt_json, created_at, updated_at",
            where_clauses=[f"user_id = {_quote_sql_text(user_id)}"],
            limit=limit,
        )
        return [_load_row_json(row, "receipt_json") for row in rows]

    def get_campaign_record(self, campaign_id: str) -> dict[str, Any] | None:
        table = table_name("campaign_records", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="campaign_id, campaign_json, created_at, updated_at",
            where_clauses=[f"campaign_id = {_quote_sql_text(campaign_id)}"],
            limit=1,
        )
        if not rows:
            return None
        return _load_row_json(rows[0], "campaign_json")

    def list_campaign_records(
        self,
        *,
        user_id: str = "",
        platform: str = "",
        city: str = "",
        event_type: str = "",
        event_id: str = "",
        status: str = "",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        table = table_name("campaign_records", self.settings.table_prefix)
        clauses: list[str] = []
        if user_id:
            clauses.append(f"user_id = {_quote_sql_text(user_id)}")
        if platform:
            clauses.append(f"platform = {_quote_sql_text(platform)}")
        if city:
            clauses.append(f"city = {_quote_sql_text(city)}")
        if event_type:
            clauses.append(f"event_type = {_quote_sql_text(event_type)}")
        if event_id:
            clauses.append(f"event_id = {_quote_sql_text(event_id)}")
        if status:
            clauses.append(f"status = {_quote_sql_text(status)}")
        rows = self._query_table_rows(
            table,
            columns="campaign_id, user_id, requested_by, platform, city, event_type, event_name, event_id, campaign_name, status, plan_id, approval_request_id, execution_request_id, source_request_id, source_platform, source_user_id, campaign_json, created_at, updated_at",
            where_clauses=clauses,
            limit=limit,
        )
        return [_load_row_json(row, "campaign_json") for row in rows]

    def get_campaign_rollup_snapshot(self, snapshot_id: str) -> dict[str, Any] | None:
        table = table_name("campaign_rollup_snapshots", self.settings.table_prefix)
        rows = self._query_table_rows(
            table,
            columns="snapshot_id, campaign_id, user_id, platform, city, event_type, event_name, event_id, rollup_scope, summary, snapshot_json, created_at, updated_at",
            where_clauses=[f"snapshot_id = {_quote_sql_text(snapshot_id)}"],
            limit=1,
        )
        if not rows:
            return None
        return _load_row_json(rows[0], "snapshot_json")

    def list_campaign_rollup_snapshots(
        self,
        *,
        campaign_id: str = "",
        user_id: str = "",
        platform: str = "",
        city: str = "",
        event_type: str = "",
        event_id: str = "",
        rollup_scope: str = "",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        table = table_name("campaign_rollup_snapshots", self.settings.table_prefix)
        clauses: list[str] = []
        if campaign_id:
            clauses.append(f"campaign_id = {_quote_sql_text(campaign_id)}")
        if user_id:
            clauses.append(f"user_id = {_quote_sql_text(user_id)}")
        if platform:
            clauses.append(f"platform = {_quote_sql_text(platform)}")
        if city:
            clauses.append(f"city = {_quote_sql_text(city)}")
        if event_type:
            clauses.append(f"event_type = {_quote_sql_text(event_type)}")
        if event_id:
            clauses.append(f"event_id = {_quote_sql_text(event_id)}")
        if rollup_scope:
            clauses.append(f"rollup_scope = {_quote_sql_text(rollup_scope)}")
        rows = self._query_table_rows(
            table,
            columns="snapshot_id, campaign_id, user_id, platform, city, event_type, event_name, event_id, rollup_scope, summary, snapshot_json, created_at, updated_at",
            where_clauses=clauses,
            limit=limit,
        )
        return [_load_row_json(row, "snapshot_json") for row in rows]
