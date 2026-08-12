from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.analytics.clickhouse_store import ClickHouseAnalyticsStore
from lobster_orchestrator.core.stores.tables.campaign_records_table import (
    get_campaign_record as table_get_campaign_record,
    list_campaign_records as table_list_campaign_records,
    upsert_campaign_record as table_upsert_campaign_record,
)
from lobster_orchestrator.core.stores.tables.campaign_rollup_snapshots_table import (
    get_campaign_rollup_snapshot as table_get_campaign_rollup_snapshot,
    list_campaign_rollup_snapshots as table_list_campaign_rollup_snapshots,
    save_campaign_rollup_snapshot as table_save_campaign_rollup_snapshot,
)


logger = get_logger(__name__)


def _analytics_store(store: Any) -> ClickHouseAnalyticsStore | None:
    analytics_store = getattr(store, "analytics_store", None)
    if analytics_store is None:
        return None
    if not getattr(analytics_store, "enabled", False):
        return None
    return analytics_store


def save_campaign_record(store: Any, record: dict[str, Any]) -> dict[str, Any]:
    return table_upsert_campaign_record(store, record)


def get_campaign_record(store: Any, campaign_id: str) -> dict[str, Any] | None:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            record = analytics_store.get_campaign_record(campaign_id)
            if record is not None:
                return record
        except Exception as exc:
            logger.warning("ClickHouse 读取广告记录失败，回退 MySQL campaign_id=%s error=%s", campaign_id, exc)
    return table_get_campaign_record(store, campaign_id)


def list_campaign_records(
    store: Any,
    user_id: str = "",
    platform: str = "",
    city: str = "",
    event_type: str = "",
    event_id: str = "",
    status: str = "",
    limit: int = 20,
) -> list[dict[str, Any]]:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            return analytics_store.list_campaign_records(
                user_id=user_id,
                platform=platform,
                city=city,
                event_type=event_type,
                event_id=event_id,
                status=status,
                limit=limit,
            )
        except Exception as exc:
            logger.warning(
                "ClickHouse 读取广告记录列表失败，回退 MySQL user_id=%s platform=%s city=%s event_type=%s event_id=%s status=%s error=%s",
                user_id,
                platform,
                city,
                event_type,
                event_id,
                status,
                exc,
            )
    return table_list_campaign_records(
        store,
        user_id=user_id,
        platform=platform,
        city=city,
        event_type=event_type,
        event_id=event_id,
        status=status,
        limit=limit,
    )


def save_campaign_rollup_snapshot(store: Any, snapshot: dict[str, Any]) -> dict[str, Any]:
    return table_save_campaign_rollup_snapshot(store, snapshot)


def list_campaign_rollup_snapshots(
    store: Any,
    campaign_id: str = "",
    user_id: str = "",
    platform: str = "",
    city: str = "",
    event_type: str = "",
    event_id: str = "",
    rollup_scope: str = "",
    limit: int = 20,
) -> list[dict[str, Any]]:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            return analytics_store.list_campaign_rollup_snapshots(
                campaign_id=campaign_id,
                user_id=user_id,
                platform=platform,
                city=city,
                event_type=event_type,
                event_id=event_id,
                rollup_scope=rollup_scope,
                limit=limit,
            )
        except Exception as exc:
            logger.warning(
                "ClickHouse 读取广告汇总快照列表失败，回退 MySQL campaign_id=%s user_id=%s platform=%s city=%s event_type=%s event_id=%s rollup_scope=%s error=%s",
                campaign_id,
                user_id,
                platform,
                city,
                event_type,
                event_id,
                rollup_scope,
                exc,
            )
    return table_list_campaign_rollup_snapshots(
        store,
        campaign_id=campaign_id,
        user_id=user_id,
        platform=platform,
        city=city,
        event_type=event_type,
        event_id=event_id,
        rollup_scope=rollup_scope,
        limit=limit,
    )


def _compact_campaign_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "campaign_id": record.get("campaign_id", ""),
        "plan_id": record.get("plan_id", ""),
        "user_id": record.get("user_id", ""),
        "requested_by": record.get("requested_by", ""),
        "platform": record.get("platform", ""),
        "city": record.get("city", ""),
        "event_type": record.get("event_type", ""),
        "event_name": record.get("event_name", ""),
        "event_id": record.get("event_id", ""),
        "campaign_name": record.get("campaign_name", ""),
        "status": record.get("status", ""),
        "created_at": record.get("created_at", ""),
        "updated_at": record.get("updated_at", ""),
    }


def _compact_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    return {
        "snapshot_id": snapshot.get("snapshot_id", ""),
        "campaign_id": snapshot.get("campaign_id", ""),
        "platform": snapshot.get("platform", ""),
        "city": snapshot.get("city", ""),
        "event_type": snapshot.get("event_type", ""),
        "event_name": snapshot.get("event_name", ""),
        "event_id": snapshot.get("event_id", ""),
        "rollup_scope": snapshot.get("rollup_scope", ""),
        "summary": snapshot.get("summary", ""),
        "created_at": snapshot.get("created_at", ""),
    }


def _build_scope_summary(records: list[dict[str, Any]], snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    summary_lines: list[str] = []
    if records:
        last = records[0]
        summary_lines.append(
            "最近广告 {campaign_name} | {platform} | {city} | {event_type} | {status}".format(
                campaign_name=last.get("campaign_name", "") or last.get("campaign_id", ""),
                platform=last.get("platform", ""),
                city=last.get("city", ""),
                event_type=last.get("event_type", ""),
                status=last.get("status", ""),
            )
        )
    if snapshots:
        summary_lines.append(f"最近汇总 {snapshots[0].get('rollup_scope', '')}: {snapshots[0].get('summary', '')}")
    return {
        "record_count": len(records),
        "snapshot_count": len(snapshots),
        "summary": "；".join([item for item in summary_lines if item]),
        "records": [_compact_campaign_record(item) for item in records[:8]],
        "snapshots": [_compact_snapshot(item) for item in snapshots[:8]],
    }


def build_campaign_history_context(
    store: Any,
    *,
    user_id: str = "",
    platform: str = "",
    city: str = "",
    event_type: str = "",
    event_name: str = "",
    event_id: str = "",
    campaign_id: str = "",
    limit: int = 8,
) -> dict[str, Any]:
    logger.info(
        "构建广告历史上下文 user_id=%s platform=%s city=%s event_type=%s event_id=%s campaign_id=%s",
        user_id,
        platform,
        city,
        event_type,
        event_id,
        campaign_id,
    )
    same_key_records = list_campaign_records(
        store,
        user_id=user_id,
        platform=platform,
        city=city,
        event_type=event_type,
        event_id=event_id,
        limit=limit,
    )
    same_city_records = list_campaign_records(store, user_id=user_id, city=city, limit=limit)
    same_event_records = list_campaign_records(
        store,
        user_id=user_id,
        event_type=event_type,
        event_id=event_id,
        limit=limit,
    )
    platform_records = list_campaign_records(store, user_id=user_id, platform=platform, limit=limit)
    city_platform_snapshots = list_campaign_rollup_snapshots(
        store,
        user_id=user_id,
        platform=platform,
        city=city,
        event_type=event_type,
        event_id=event_id,
        rollup_scope="event_platform",
        limit=limit,
    )
    event_all_platform_snapshots = list_campaign_rollup_snapshots(
        store,
        user_id=user_id,
        event_type=event_type,
        event_id=event_id,
        rollup_scope="event_all_platforms",
        limit=limit,
    )
    city_all_platform_snapshots = list_campaign_rollup_snapshots(
        store,
        user_id=user_id,
        city=city,
        rollup_scope="city_all_platforms",
        limit=limit,
    )
    platform_all_city_snapshots = list_campaign_rollup_snapshots(
        store,
        user_id=user_id,
        platform=platform,
        rollup_scope="platform_all_cities",
        limit=limit,
    )
    return {
        "focus": {
            "campaign_id": campaign_id,
            "user_id": user_id,
            "platform": platform,
            "city": city,
            "event_type": event_type,
            "event_name": event_name,
            "event_id": event_id,
        },
        "same_key": _build_scope_summary(same_key_records, city_platform_snapshots),
        "same_city": _build_scope_summary(same_city_records, city_all_platform_snapshots),
        "same_event": _build_scope_summary(same_event_records, event_all_platform_snapshots),
        "platform_scope": _build_scope_summary(platform_records, platform_all_city_snapshots),
        "rollup_snapshots": {
            "event_platform": [_compact_snapshot(item) for item in city_platform_snapshots[:limit]],
            "event_all_platforms": [_compact_snapshot(item) for item in event_all_platform_snapshots[:limit]],
            "city_all_platforms": [_compact_snapshot(item) for item in city_all_platform_snapshots[:limit]],
            "platform_all_cities": [_compact_snapshot(item) for item in platform_all_city_snapshots[:limit]],
        },
        "analysis_layers": [
            {
                "name": "user_requirements",
                "priority": 10,
                "description": "先看用户硬性要求，城市必须命中，时间窗和预算优先级最高。",
            },
            {
                "name": "platform_rules",
                "priority": 20,
                "description": "再看各平台专属规则和通用规则，平台规则高于通用规则。",
            },
            {
                "name": "historical_context",
                "priority": 30,
                "description": "再看同城市同展会类型、同平台、全平台历史表现。",
            },
            {
                "name": "current_metrics",
                "priority": 40,
                "description": "最后结合当前实时数据和交叉维度结果做最终动作判断。",
            },
        ],
    }
