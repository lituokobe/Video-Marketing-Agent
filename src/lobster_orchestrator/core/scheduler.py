from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from lobster_orchestrator.core.settings import get_campaign_policy_path


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(value: str) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@dataclass(slots=True)
class ScheduledCheckpoint:
    name: str
    after_minutes: int
    reason: str
    priority: int = 100
    action_focus: list[str] = field(default_factory=list)
    scope: str = "campaign"
    summary_target: str = "campaign"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@lru_cache(maxsize=1)
def _load_campaign_policy() -> dict[str, Any]:
    path = Path(get_campaign_policy_path()).expanduser()
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def build_campaign_checkpoints(
    *,
    start_at: str = "",
    end_at: str = "",
    lifecycle_stage: str = "",
    budget: float | None = None,
    interval_minutes: int = 15,
) -> dict[str, Any]:
    policy = _load_campaign_policy()
    now = _now()
    start_dt = _parse_dt(start_at) or now
    end_dt = _parse_dt(end_at)
    lifetime_hours = None
    if end_dt is not None:
        lifetime_hours = max(0.0, (end_dt - start_dt).total_seconds() / 3600.0)
    default_interval = int(policy.get("default_self_check_interval_minutes", interval_minutes))
    selected: list[int] = []
    if lifetime_hours is None:
        lifetime_hours = 24.0
    horizon_minutes = max(60, int(lifetime_hours * 60))
    lifecycle_checkpoints = policy.get("lifecycle_checkpoints", {})
    if isinstance(lifecycle_checkpoints, dict):
        selected = [int(item) for item in lifecycle_checkpoints.get(lifecycle_stage or "default", []) if str(item).strip()]
        if not selected:
            selected = [int(item) for item in lifecycle_checkpoints.get("default", []) if str(item).strip()]
    if not selected:
        step = max(15, default_interval)
        selected = list(range(step, horizon_minutes + 1, step))
        if lifecycle_stage in {"prelaunch", "warmup"}:
            selected = selected[: max(1, min(8, len(selected)))]
        elif lifecycle_stage in {"mature"}:
            selected = selected[: max(1, min(16, len(selected)))]
        elif lifecycle_stage in {"decay", "closing"}:
            selected = selected[: max(1, min(12, len(selected)))]

    checkpoints: list[ScheduledCheckpoint] = []
    for index, minutes in enumerate(selected, start=1):
        checkpoints.append(
            ScheduledCheckpoint(
                name=f"{lifecycle_stage or 'campaign'}_check_{index}",
                after_minutes=minutes,
                reason="按广告生命周期阶段自动巡检成本、点击、转化与预算使用情况",
                priority=index,
                action_focus=["cost", "click", "conversion", "budget"],
                scope="ad",
                summary_target="ad",
            )
        )
    daily_rollup_at = "00:05"
    return {
        "start_at": start_dt.isoformat(),
        "end_at": None if end_dt is None else end_dt.isoformat(),
        "lifetime_hours": lifetime_hours,
        "daily_rollup_at": daily_rollup_at,
        "budget": budget,
        "checkpoints": [item.to_dict() for item in checkpoints],
    }


def build_daily_rollup_window(*, start_at: str = "", end_at: str = "") -> dict[str, Any]:
    start_dt = _parse_dt(start_at)
    end_dt = _parse_dt(end_at)
    return {
        "summary_at": "00:05",
        "start_at": None if start_dt is None else start_dt.isoformat(),
        "end_at": None if end_dt is None else end_dt.isoformat(),
        "compare_windows": ["yesterday", "last_3_days", "since_launch"],
    }


def build_midnight_learning_plan(
    *,
    start_at: str = "",
    end_at: str = "",
    event_id: str = "",
    event_name: str = "",
    platform: str = "",
    city: str = "",
) -> dict[str, Any]:
    policy = _load_campaign_policy()
    start_dt = _parse_dt(start_at)
    end_dt = _parse_dt(end_at)
    schedule_at = str(policy.get("midnight_learning_at", "00:10"))
    window = str(policy.get("midnight_learning_window", "00:00-00:20"))
    return {
        "enabled": True,
        "schedule_at": schedule_at,
        "window": window,
        "summary_target": "event_all_platforms",
        "reason": "每天零点把 15 分钟自检、平台汇总和历史数据合并，生成自我进化摘要。",
        "compare_windows": ["yesterday", "last_7_days", "since_launch"],
        "filters": {
            "event_id": event_id,
            "event_name": event_name,
            "platform": platform,
            "city": city,
        },
        "start_at": None if start_dt is None else start_dt.isoformat(),
        "end_at": None if end_dt is None else end_dt.isoformat(),
    }


def build_rollup_layers(
    *,
    platform: str = "",
    city: str = "",
    event_id: str = "",
    event_name: str = "",
    channels: list[str] | None = None,
) -> list[dict[str, Any]]:
    policy = _load_campaign_policy()
    channel_list = [str(item).strip() for item in (channels or []) if str(item).strip()]
    custom_layers = policy.get("rollup_layers", [])
    if isinstance(custom_layers, list) and custom_layers:
        rollup_layers = [dict(item) for item in custom_layers if isinstance(item, dict)]
    else:
        rollup_layers = [
            {
                "scope": "ad",
                "summary_target": "ad",
                "group_by": ["ad_id"],
                "reason": "单条广告的单维和交叉分析",
                "priority": 10,
            }
        ]
        if platform and city:
            rollup_layers.append(
                {
                    "scope": "platform_city",
                    "summary_target": "platform_city",
                    "group_by": ["platform", "city"],
                    "reason": "同平台同城市广告汇总，优先看渠道内协同和重复投放",
                    "priority": 20,
                }
            )
        if event_id or event_name:
            rollup_layers.append(
                {
                    "scope": "event_city",
                    "summary_target": "event_city",
                    "group_by": ["event_id", "city"],
                    "event_id": event_id,
                    "event_name": event_name,
                    "reason": "同展会同城市广告汇总，优先看事件级转化和成本",
                    "priority": 30,
                }
            )
            rollup_layers.append(
                {
                    "scope": "event_platform",
                    "summary_target": "event_platform",
                    "group_by": ["event_id", "platform"],
                    "event_id": event_id,
                    "event_name": event_name,
                    "reason": "同展会同平台广告汇总，优先看平台效果差异",
                    "priority": 40,
                }
            )
            rollup_layers.append(
                {
                    "scope": "event_all_platforms",
                    "summary_target": "event_all_platforms",
                    "group_by": ["event_id"],
                    "event_id": event_id,
                    "event_name": event_name,
                    "reason": "同展会全平台汇总，优先看展会级总成本和总转化",
                    "priority": 50,
                }
            )
        if city and channel_list:
            rollup_layers.append(
                {
                    "scope": "city_all_platforms",
                    "summary_target": "city_all_platforms",
                    "group_by": ["city"],
                    "platforms": channel_list,
                    "reason": "同城市全平台汇总，优先看城市级预算分配和结构协同",
                    "priority": 60,
                }
            )
        if channel_list:
            rollup_layers.append(
                {
                    "scope": "platform_all_cities",
                    "summary_target": "platform_all_cities",
                    "group_by": ["platform"],
                    "platforms": channel_list,
                    "reason": "同平台跨城市汇总，优先看平台整体策略和渠道差异",
                    "priority": 70,
                }
            )
    rollup_layers.sort(key=lambda item: item.get("priority", 100))
    return rollup_layers
