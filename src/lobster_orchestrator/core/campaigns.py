from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import re
from typing import Any

from lobster_orchestrator.core.formulas import build_formula_context
from lobster_orchestrator.core.rules import build_platform_rulebook_context
from lobster_orchestrator.core.scheduler import (
    build_campaign_checkpoints,
    build_daily_rollup_window,
    build_midnight_learning_plan,
    build_rollup_layers,
)


_CITY_HINTS = [
    "北京",
    "上海",
    "广州",
    "深圳",
    "杭州",
    "成都",
    "天津",
    "重庆",
    "南京",
    "苏州",
    "武汉",
    "西安",
    "长沙",
    "郑州",
    "青岛",
    "厦门",
    "宁波",
    "无锡",
    "佛山",
    "合肥",
    "福州",
    "济南",
    "昆明",
    "沈阳",
    "大连",
    "哈尔滨",
    "长春",
    "石家庄",
    "太原",
    "南昌",
    "贵阳",
    "南宁",
    "海口",
    "乌鲁木齐",
    "呼和浩特",
    "兰州",
    "银川",
    "西宁",
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_date_range(text: str) -> tuple[str, str]:
    match = re.search(
        r"(?P<start>\d{4}-\d{2}-\d{2})(?:\s*(?:到|至|-|—|~)\s*)(?P<end>\d{4}-\d{2}-\d{2})",
        text,
    )
    if not match:
        return "", ""
    return match.group("start"), match.group("end")


def _parse_budget(text: str) -> float | None:
    match = re.search(r"预算\s*([0-9]+(?:\.[0-9]+)?)\s*([Ww万]?)", text)
    if not match:
        return None
    value = float(match.group(1))
    if match.group(2):
        value *= 10000
    return value


def _parse_target_cpa(text: str) -> float | None:
    match = re.search(r"(?:成本|CPA|cpa)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:元)?(?:/|每)?(?:条)?线索", text)
    if match:
        return float(match.group(1))
    match = re.search(r"(?:成本|CPA|cpa)\s*([0-9]+(?:\.[0-9]+)?)", text)
    if match:
        return float(match.group(1))
    return None


def _parse_city(text: str) -> str:
    for city in _CITY_HINTS:
        if city in text:
            return city
    match = re.search(r"([一-龥]{2,6})(?:车展|展会|发布会|峰会)", text)
    if match:
        return match.group(1)
    return ""


def _parse_launch_hint(text: str) -> str:
    start, _ = _parse_date_range(text)
    return start


def _parse_event_id(text: str) -> str:
    match = re.search(r"(?:展会id|event_id|eventid|活动id|campaign_id)\s*[:：]?\s*([0-9A-Za-z_-]+)", text, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return ""


def _parse_platforms(text: str) -> list[str]:
    lowered = (text or "").lower()
    platforms: list[str] = []
    platform_aliases = {
        "douyin": ["抖音", "douyin"],
        "kuaishou": ["快手", "kuaishou"],
        "wechat_video": ["视频号", "微信视频号", "wechat_video"],
    }
    for platform, aliases in platform_aliases.items():
        for alias in aliases:
            if alias.isascii():
                if alias.lower() in lowered:
                    platforms.append(platform)
                    break
            elif alias in text:
                platforms.append(platform)
                break
    return list(dict.fromkeys(platforms))


def _parse_event_type(text: str) -> str:
    event_type_aliases = [
        ("车展", "车展"),
        ("展会", "展会"),
        ("发布会", "发布会"),
        ("峰会", "峰会"),
        ("论坛", "论坛"),
        ("路演", "路演"),
        ("活动", "活动"),
        ("招商会", "招商会"),
        ("沙龙", "沙龙"),
        ("博览会", "博览会"),
    ]
    for keyword, normalized in event_type_aliases:
        if keyword in text:
            return normalized
    return ""


def _parse_money_value(text: str, labels: list[str]) -> float | None:
    for label in labels:
        pattern = rf"(?:{label})\s*([0-9]+(?:\.[0-9]+)?)\s*([Ww万]?)"
        match = re.search(pattern, text)
        if not match:
            continue
        value = float(match.group(1))
        if match.group(2):
            value *= 10000
        return value
    return None


def _parse_total_cost(text: str) -> float | None:
    return _parse_money_value(text, ["总成本", "总预算", "预算", "总投放", "总花费"])


def _parse_daily_budget(text: str) -> float | None:
    return _parse_money_value(text, ["每日预算", "日预算", "每天预算"])


def _parse_daily_cost(text: str) -> float | None:
    return _parse_money_value(text, ["每日成本", "日成本", "每天成本"])


def _parse_daily_hours(text: str) -> float | None:
    match = re.search(r"(?:每天|每日|日投放)\s*([0-9]+(?:\.[0-9]+)?)\s*小时", text)
    if match:
        return float(match.group(1))
    return None


def _parse_time_window(text: str) -> tuple[str, str]:
    match = re.search(
        r"(?P<start>[0-2]?\d[:点][0-5]?\d?)(?:\s*(?:到|至|-|—|~)\s*)(?P<end>[0-2]?\d[:点][0-5]?\d?)",
        text,
    )
    if not match:
        return "", ""
    return match.group("start"), match.group("end")


@dataclass(slots=True)
class CampaignSpec:
    platform: str
    objective: str = "lead_generation"
    campaign_name: str = ""
    event_id: str = ""
    event_name: str = ""
    event_type: str = ""
    city: str = ""
    regions: list[str] = field(default_factory=list)
    platforms: list[str] = field(default_factory=list)
    budget: float | None = None
    total_cost: float | None = None
    daily_budget: float | None = None
    daily_cost: float | None = None
    target_cpa: float | None = None
    target_ctr: float | None = None
    target_cvr: float | None = None
    target_roi: float | None = None
    launch_at: str = ""
    end_at: str = ""
    daily_window_start: str = ""
    daily_window_end: str = ""
    daily_hours: float | None = None
    daily_check_interval_minutes: int = 15
    raw_text: str = ""
    keywords: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class CampaignContext:
    spec: CampaignSpec
    formula_context: dict[str, Any]
    lifecycle_stage: str
    lifecycle_reason: str
    automation_schedule: dict[str, Any]
    daily_rollup: dict[str, Any]
    midnight_learning: dict[str, Any]
    rollup_layers: list[dict[str, Any]]
    self_check_plan: dict[str, Any]
    optimization_focus: list[str] = field(default_factory=list)
    control_policy: str = "guarded"
    stage_score: float = 0.0
    hard_requirements: dict[str, Any] = field(default_factory=dict)
    platform_rules_context: dict[str, Any] = field(default_factory=dict)
    historical_context: dict[str, Any] = field(default_factory=dict)
    analysis_layers: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "spec": self.spec.to_dict(),
            "formula_context": self.formula_context,
            "lifecycle_stage": self.lifecycle_stage,
            "lifecycle_reason": self.lifecycle_reason,
            "automation_schedule": self.automation_schedule,
            "daily_rollup": self.daily_rollup,
            "midnight_learning": self.midnight_learning,
            "rollup_layers": list(self.rollup_layers),
            "self_check_plan": self.self_check_plan,
            "optimization_focus": list(self.optimization_focus),
            "control_policy": self.control_policy,
            "stage_score": self.stage_score,
            "hard_requirements": dict(self.hard_requirements),
            "platform_rules_context": dict(self.platform_rules_context),
            "historical_context": dict(self.historical_context),
            "analysis_layers": list(self.analysis_layers),
        }


def parse_campaign_spec(command_text: str, platform: str = "", objective: str = "lead_generation") -> CampaignSpec:
    text = command_text or ""
    budget = _parse_budget(text)
    total_cost = _parse_total_cost(text)
    daily_budget = _parse_daily_budget(text)
    daily_cost = _parse_daily_cost(text)
    target_cpa = _parse_target_cpa(text)
    city = _parse_city(text)
    platforms = _parse_platforms(text)
    event_id = _parse_event_id(text)
    event_type = _parse_event_type(text)
    launch_at = _parse_launch_hint(text)
    start_at, end_at = _parse_date_range(text)
    daily_window_start, daily_window_end = _parse_time_window(text)
    daily_hours = _parse_daily_hours(text)
    campaign_name = ""
    event_title = event_type or ("车展" if "车展" in text else "展会" if "展会" in text else "")
    if city and event_title:
        campaign_name = f"{city}{event_title}投放"
    if not campaign_name:
        campaign_name = text[:48].strip()
    keywords = []
    for kw in [
        "车展",
        "展会",
        "发布会",
        "峰会",
        "论坛",
        "路演",
        "活动",
        "招商会",
        "沙龙",
        "获客",
        "留资",
        "线索",
        "成本",
        "预算",
        "北京",
        "抖音",
        "快手",
        "视频号",
        "调优",
        "自检",
        "巡检",
    ]:
        if kw in text:
            keywords.append(kw)
    event_name = event_type or ""
    return CampaignSpec(
        platform=platform,
        objective=objective,
        campaign_name=campaign_name,
        event_id=event_id,
        event_name=event_name,
        event_type=event_type,
        city=city,
        regions=[city] if city else [],
        platforms=platforms or ([platform] if platform else []),
        budget=budget,
        total_cost=total_cost,
        daily_budget=daily_budget,
        daily_cost=daily_cost,
        target_cpa=target_cpa,
        launch_at=start_at or launch_at,
        end_at=end_at,
        daily_window_start=daily_window_start,
        daily_window_end=daily_window_end,
        daily_hours=daily_hours,
        daily_check_interval_minutes=15,
        raw_text=text,
        keywords=keywords,
    )


def build_hard_requirements(spec: CampaignSpec) -> dict[str, Any]:
    required_fields = {
        "city": spec.city,
    }
    optional_fields = {
        "platforms": list(spec.platforms),
        "event_type": spec.event_type,
        "event_name": spec.event_name,
        "event_id": spec.event_id,
        "campaign_name": spec.campaign_name,
        "budget": spec.budget,
        "total_cost": spec.total_cost,
        "daily_budget": spec.daily_budget,
        "daily_cost": spec.daily_cost,
        "target_cpa": spec.target_cpa,
        "target_ctr": spec.target_ctr,
        "target_cvr": spec.target_cvr,
        "target_roi": spec.target_roi,
        "launch_at": spec.launch_at,
        "end_at": spec.end_at,
        "daily_window_start": spec.daily_window_start,
        "daily_window_end": spec.daily_window_end,
        "daily_hours": spec.daily_hours,
        "daily_check_interval_minutes": spec.daily_check_interval_minutes,
        "keywords": list(spec.keywords),
    }
    missing_required = [field for field, value in required_fields.items() if not str(value or "").strip()]
    return {
        "required_fields": required_fields,
        "optional_fields": optional_fields,
        "missing_required_fields": missing_required,
        "requires_clarification": bool(missing_required),
        "raw_text": spec.raw_text,
        "platform": spec.platform,
        "objective": spec.objective,
    }


def build_analysis_layers(
    *,
    spec: CampaignSpec,
    platform_rules_context: dict[str, Any],
    historical_context: dict[str, Any],
) -> list[dict[str, Any]]:
    return [
        {
            "name": "user_hard_requirements",
            "priority": 10,
            "description": "先满足用户硬性要求，尤其是城市、时间窗、预算和目标成本。",
            "context": build_hard_requirements(spec),
        },
        {
            "name": "platform_rules",
            "priority": 20,
            "description": "再看平台专属规则和通用规则，平台专属优先。",
            "context": platform_rules_context,
        },
        {
            "name": "historical_context",
            "priority": 30,
            "description": "再看同城市、同展会类型、同平台和全平台的历史表现。",
            "context": historical_context,
        },
        {
            "name": "current_metrics",
            "priority": 40,
            "description": "最后结合当前实时数据和交叉维度分析做判断。",
            "context": {},
        },
    ]


def _lifecycle_from_formula(spec: CampaignSpec, formula_context: dict[str, Any]) -> tuple[str, str, float, list[str], str]:
    snapshot = formula_context.get("snapshot", {})
    budget_utilization = _safe_float(snapshot.get("budget_utilization"))
    roi = _safe_float(snapshot.get("roi"))
    cpa = _safe_float(snapshot.get("cpa"))
    ctr = _safe_float(snapshot.get("ctr"))
    cvr = _safe_float(snapshot.get("cvr"))
    spend_drop_rate = _safe_float(snapshot.get("spend_drop_rate"))
    frequency = _safe_float(snapshot.get("frequency"))
    overlap_rate = _safe_float(snapshot.get("overlap_rate"))
    stage_score = 0.0
    focus: list[str] = []
    if budget_utilization is not None:
        stage_score += min(1.0, max(0.0, budget_utilization))
    if roi is not None and spec.target_roi is not None:
        stage_score += min(1.0, max(0.0, roi / max(spec.target_roi, 0.1)))
    if cpa is not None and spec.target_cpa is not None:
        stage_score += 1.0 if cpa <= spec.target_cpa else 0.2
    if ctr is not None and ctr >= 0.02:
        stage_score += 0.3
    if cvr is not None and cvr >= 0.03:
        stage_score += 0.3

    stage = "warmup"
    reason = "投放初期，优先观察学习期和样本量变化。"
    if spec.end_at:
        stage = "growth"
        reason = "有明确结束日期，当前以稳定放量和成本控制为主。"
    if spend_drop_rate is not None and spend_drop_rate >= 0.15:
        stage = "decay"
        reason = "消耗下滑明显，进入衰减或竞争加剧阶段。"
    if overlap_rate is not None and overlap_rate >= 0.2:
        focus.append("structure")
        reason = "计划重叠偏高，先处理结构，再做放量。"
    if frequency is not None and frequency >= 3.5:
        focus.append("creative")
        reason = "频次偏高，素材疲劳风险升高。"
    if cpa is not None and spec.target_cpa is not None and cpa > spec.target_cpa * 1.25:
        focus.append("conversion")
        reason = "成本明显高于目标，优先修复转化链路。"
    if roi is not None and spec.target_roi is not None and roi < spec.target_roi:
        focus.append("budget")
        reason = "ROI 低于目标，先压无效预算再优化。"
    if ctr is not None and spec.target_cpa is not None and cpa is not None and cpa <= spec.target_cpa and cvr is not None and cvr < 0.03:
        focus.append("conversion")
        reason = "点击成本不高但转化偏弱，优先修承接。"
    if ctr is not None and ctr < 0.02:
        focus.append("creative")
        reason = "点击偏弱，优先优化素材和钩子。"
    if not focus:
        focus = ["budget", "conversion"]
    if stage_score >= 2.0 and (roi is None or spec.target_roi is None or roi >= spec.target_roi):
        stage = "mature"
        reason = "进入成熟放量阶段，优先稳态扩量和控波动。"
    return stage, reason, round(stage_score, 3), list(dict.fromkeys(focus))


def build_campaign_context(
    *,
    command_text: str,
    metrics: dict[str, Any],
    platform: str = "",
    objective: str = "lead_generation",
    hard_requirements: dict[str, Any] | None = None,
    platform_rules_context: dict[str, Any] | None = None,
    historical_context: dict[str, Any] | None = None,
    analysis_layers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    spec = parse_campaign_spec(command_text, platform=platform, objective=objective)
    formula_context = build_formula_context(metrics, targets=metrics)
    lifecycle_stage, lifecycle_reason, stage_score, optimization_focus = _lifecycle_from_formula(spec, formula_context)
    automation_schedule = build_campaign_checkpoints(
        start_at=spec.launch_at,
        end_at=spec.end_at,
        lifecycle_stage=lifecycle_stage,
        budget=spec.budget,
        interval_minutes=spec.daily_check_interval_minutes,
    )
    daily_rollup = build_daily_rollup_window(start_at=spec.launch_at, end_at=spec.end_at)
    midnight_learning = build_midnight_learning_plan(
        start_at=spec.launch_at,
        end_at=spec.end_at,
        event_id=spec.event_id,
        event_name=spec.event_name,
        platform=platform or spec.platform,
        city=spec.city,
    )
    rollup_layers = build_rollup_layers(
        platform=platform or spec.platform,
        city=spec.city,
        event_id=spec.event_id,
        event_name=spec.event_name,
        channels=spec.platforms or ([platform] if platform else []),
    )
    resolved_hard_requirements = hard_requirements or build_hard_requirements(spec)
    resolved_platform_rules_context = platform_rules_context or build_platform_rulebook_context(
        spec.platforms or ([platform] if platform else []),
        campaign_context={"spec": spec.to_dict(), "hard_requirements": resolved_hard_requirements},
    )
    resolved_historical_context = historical_context or {}
    resolved_analysis_layers = analysis_layers or build_analysis_layers(
        spec=spec,
        platform_rules_context=resolved_platform_rules_context,
        historical_context=resolved_historical_context,
    )
    self_check_plan = {
        "enabled": True,
        "interval_minutes": spec.daily_check_interval_minutes,
        "scope": "all_ads",
        "reason": "所有广告统一按 15 分钟自检一次，异常时自动调优或通知用户。",
        "automation": {
            "platforms": list(spec.platforms),
            "city": spec.city,
            "event_id": spec.event_id,
            "event_name": spec.event_name,
        },
        "checkpoints": [
            {
                "name": "self_check_15m",
                "after_minutes": spec.daily_check_interval_minutes,
                "scope": "ad",
                "summary_target": "ad",
                "reason": "每 15 分钟复查成本、点击、转化、预算与生命周期。",
            }
        ],
    }
    control_policy = "guarded" if lifecycle_stage in {"prelaunch", "warmup", "decay"} else "balanced"
    return CampaignContext(
        spec=spec,
        formula_context=formula_context,
        lifecycle_stage=lifecycle_stage,
        lifecycle_reason=lifecycle_reason,
        automation_schedule=automation_schedule,
        daily_rollup=daily_rollup,
        midnight_learning=midnight_learning,
        rollup_layers=rollup_layers,
        self_check_plan=self_check_plan,
        optimization_focus=optimization_focus,
        control_policy=control_policy,
        stage_score=stage_score,
        hard_requirements=resolved_hard_requirements,
        platform_rules_context=resolved_platform_rules_context,
        historical_context=resolved_historical_context,
        analysis_layers=resolved_analysis_layers,
    ).to_dict()


def build_daily_learning_digest(
    *,
    command_text: str,
    metrics: dict[str, Any],
    insights: list[dict[str, Any]],
    action_logs: list[dict[str, Any]] | None = None,
    platform: str = "",
) -> dict[str, Any]:
    spec = parse_campaign_spec(command_text, platform=platform)
    formula_context = build_formula_context(metrics, targets=metrics)
    stage, reason, stage_score, focus = _lifecycle_from_formula(spec, formula_context)
    top_insights = [str(item.get("summary", "")) for item in insights[:5] if item.get("summary")]
    logs = list(action_logs or [])
    rollup_layers = build_rollup_layers(
        platform=platform,
        city=spec.city,
        event_id=spec.event_id,
        event_name=spec.event_name,
        channels=spec.platforms or ([platform] if platform else []),
    )
    return {
        "platform": platform,
        "campaign_spec": spec.to_dict(),
        "lifecycle_stage": stage,
        "lifecycle_reason": reason,
        "stage_score": stage_score,
        "optimization_focus": focus,
        "top_insights": top_insights,
        "action_logs": logs,
        "formula_context": formula_context,
        "rollup_layers": rollup_layers,
        "self_check_plan": {
            "enabled": True,
            "interval_minutes": spec.daily_check_interval_minutes,
            "scope": "all_ads",
            "reason": "每日 15 分钟自检得到的广告日志会进入日结学习摘要。",
        },
        "midnight_learning": build_midnight_learning_plan(
            start_at=spec.launch_at,
            end_at=spec.end_at,
            event_id=spec.event_id,
            event_name=spec.event_name,
            platform=platform,
            city=spec.city,
        ),
        "summary_at": _now_iso(),
    }
