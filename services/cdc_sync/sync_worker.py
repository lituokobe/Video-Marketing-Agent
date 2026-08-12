from __future__ import annotations

"""
CDC 同步服务。

默认链路：
MySQL -> Debezium / Canal -> Kafka -> 本服务 -> ClickHouse

这份实现按“同名表、同字段”做自动同步：
- source.table 作为 ClickHouse 表名
- insert / update / read 事件写 after 快照
- delete 事件写 before 快照

说明：
- 这是最小可用的自动同步实现，不做复杂字段映射
- 如果 ClickHouse 表是 append-only，这会以快照方式累计变更
- 如果后面要做真正的删除语义，需要把目标表改成支持版本/软删的引擎
"""

from collections import defaultdict
from dataclasses import dataclass
import json
import os
import sys
import time
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from lobster_orchestrator.core.settings import get_analytics_settings


try:  # pragma: no cover
    from confluent_kafka import Consumer, KafkaError  # type: ignore
except Exception:  # pragma: no cover
    Consumer = None
    KafkaError = None


def _load_project_env() -> None:
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    env_path = os.path.join(project_root, ".env")
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and (key not in os.environ or not os.environ.get(key)):
                    os.environ[key] = value
    except OSError:
        return


_load_project_env()


@dataclass(slots=True)
class CDCEvent:
    table: str
    operation: str
    key: dict[str, Any]
    before: dict[str, Any]
    after: dict[str, Any]
    ts_ms: int


class ClickHouseBatchWriter:
    def __init__(self, *, enabled: bool = False) -> None:
        self.enabled = enabled
        self.settings = get_analytics_settings()

    @property
    def base_url(self) -> str:
        scheme = str(self.settings.http_scheme or "http").strip().rstrip(":/")
        host = str(self.settings.hostname or "127.0.0.1").strip()
        port = int(self.settings.port or 8123)
        return f"{scheme}://{host}:{port}"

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
            return response.read().decode("utf-8")

    @staticmethod
    def _normalize_value(value: Any) -> Any:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if value is None:
            return ""
        return value

    def _normalize_record(self, record: dict[str, Any]) -> dict[str, Any]:
        normalized: dict[str, Any] = {}
        for key, value in record.items():
            if key in {"source", "ts_ms", "op", "before", "after", "key"}:
                continue
            normalized[key] = self._normalize_value(value)
        return normalized

    def _extract_rows(self, event: CDCEvent) -> list[dict[str, Any]]:
        operation = (event.operation or "").lower().strip()
        if operation in {"c", "r", "i"}:
            source = event.after or {}
        elif operation == "u":
            source = event.after or event.before or {}
        elif operation == "d":
            source = event.before or event.after or {}
        else:
            source = event.after or event.before or {}
        row = self._normalize_record(dict(source))
        return [row] if row else []

    def _write_rows(self, table: str, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        payload_lines = [
            json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str)
            for row in rows
        ]
        sql = f"INSERT INTO `{table}` FORMAT JSONEachRow\n" + "\n".join(payload_lines)
        try:
            self._request(sql)
            return len(rows)
        except (HTTPError, URLError) as exc:  # pragma: no cover
            raise RuntimeError(f"ClickHouse 写入失败 table={table}: {exc}") from exc

    def write_events(self, events: Iterable[CDCEvent]) -> int:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        total_rows = 0
        for event in events:
            table = str(event.table or "").strip()
            if not table:
                continue
            rows = self._extract_rows(event)
            if not rows:
                continue
            grouped[table].extend(rows)
        for table, rows in grouped.items():
            total_rows += self._write_rows(table, rows)
        return total_rows


class CDCSyncWorker:
    def __init__(self, consumer_config: dict[str, Any] | None = None) -> None:
        self.consumer_config = consumer_config or {}
        self.consumer = Consumer(self.consumer_config) if Consumer is not None else None
        self.writer = ClickHouseBatchWriter(enabled=True)

    def parse_event(self, payload: dict[str, Any]) -> CDCEvent:
        source = dict(payload.get("source", {}))
        after = payload.get("after") or {}
        before = payload.get("before") or {}
        key = payload.get("key") or {}
        return CDCEvent(
            table=str(source.get("table", "")),
            operation=str(payload.get("op", "")),
            key=dict(key) if isinstance(key, dict) else {},
            before=dict(before) if isinstance(before, dict) else {},
            after=dict(after) if isinstance(after, dict) else {},
            ts_ms=int(payload.get("ts_ms", 0) or 0),
        )

    def consume_messages(self, messages: Iterable[dict[str, Any]]) -> int:
        events = [self.parse_event(message) for message in messages]
        return self.writer.write_events(events)

    def consume_json_lines(self, raw_lines: Iterable[str]) -> int:
        messages = []
        for line in raw_lines:
            text = line.strip()
            if not text:
                continue
            messages.append(json.loads(text))
        return self.consume_messages(messages)

    def run_forever(self) -> None:  # pragma: no cover
        if self.consumer is None:
            raise RuntimeError("confluent_kafka is not installed")
        topics_raw = os.getenv("LOBSTER_CDC_KAFKA_TOPICS", "").strip()
        topics = [item.strip() for item in topics_raw.split(",") if item.strip()]
        if not topics:
            raise RuntimeError("LOBSTER_CDC_KAFKA_TOPICS is empty")
        self.consumer.subscribe(topics)
        while True:
            message = self.consumer.poll(1.0)
            if message is None:
                continue
            if message.error():  # pragma: no cover
                if KafkaError is not None and message.error().code() in {
                    KafkaError.UNKNOWN_TOPIC_OR_PART,
                    KafkaError._UNKNOWN_PARTITION,  # type: ignore[attr-defined]
                }:
                    time.sleep(1.0)
                    continue
                raise RuntimeError(str(message.error()))
            payload = message.value()
            if not payload:
                continue
            data = json.loads(payload.decode("utf-8")) if isinstance(payload, (bytes, bytearray)) else json.loads(payload)
            written = self.consume_messages([data])
            if written <= 0:
                continue
            if hasattr(self.consumer, "commit"):
                self.consumer.commit(message=message, asynchronous=False)


def main() -> int:  # pragma: no cover
    worker = CDCSyncWorker(
        {
            "bootstrap.servers": os.getenv("LOBSTER_CDC_KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092"),
            "group.id": os.getenv("LOBSTER_CDC_GROUP_ID", "lobster-cdc-sync"),
            "auto.offset.reset": os.getenv("LOBSTER_CDC_OFFSET_RESET", "earliest"),
            "enable.auto.commit": False,
        }
    )
    mode = os.getenv("LOBSTER_CDC_MODE", "kafka").lower().strip()
    if mode == "stdin":
        worker.consume_json_lines(sys.stdin)
        return 0
    worker.run_forever()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
