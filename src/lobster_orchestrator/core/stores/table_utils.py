from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def table_name(base: str, prefix: str = "") -> str:
    clean_prefix = prefix.strip()
    return f"{clean_prefix}{base}" if clean_prefix else base


def json_loads(value: str | None, default: Any) -> Any:
    if value is None or value == "":
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def compact_text(text: str, limit: int = 96) -> str:
    normalized = " ".join((text or "").split()).strip()
    if not normalized:
        return ""
    if len(normalized) <= limit:
        return normalized
    return normalized[: max(1, limit - 1)].rstrip() + "…"


def dedupe_keep_order(items: list[str], limit: int | None = None) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        normalized = " ".join(str(item).split()).strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
        if limit is not None and len(result) >= limit:
            break
    return result
