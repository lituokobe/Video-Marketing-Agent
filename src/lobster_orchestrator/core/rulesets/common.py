from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from lobster_orchestrator.core.models import AnalysisInsight, ProposedAction


MetricMatcher = Callable[[dict[str, Any], list[AnalysisInsight] | None, dict[str, Any] | None], bool]
CrossMatcher = Callable[[dict[str, Any], list[AnalysisInsight], dict[str, Any] | None], bool]

SCOPE_PLATFORM = "platform"
SCOPE_COMMON = "common"
SCOPE_LABELS = {
    SCOPE_PLATFORM: "平台专属",
    SCOPE_COMMON: "通用",
}

_NUMERIC_TYPES = (int, float)


class _SafeFormatDict(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def scope_rank(scope: str) -> int:
    return 0 if normalize_scope(scope) == SCOPE_PLATFORM else 1


def normalize_scope(scope: str | None) -> str:
    value = (scope or SCOPE_COMMON).strip().lower()
    if value in {SCOPE_PLATFORM, "specific", "platform_specific", "专属", "platform-specific"}:
        return SCOPE_PLATFORM
    return SCOPE_COMMON


def scope_label(scope: str | None) -> str:
    return SCOPE_LABELS.get(normalize_scope(scope), SCOPE_LABELS[SCOPE_COMMON])


def _format_template(template: str, context: dict[str, Any]) -> str:
    try:
        return template.format_map(_SafeFormatDict(context))
    except Exception:
        return template


def _resolve_templates(value: Any, context: dict[str, Any]) -> Any:
    if isinstance(value, str):
        try:
            return value.format(**context)
        except Exception:
            return value
    if isinstance(value, dict):
        return {key: _resolve_templates(item, context) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve_templates(item, context) for item in value]
    if isinstance(value, tuple):
        return tuple(_resolve_templates(item, context) for item in value)
    return value


def _dedupe_keep_order(items: list[Any]) -> list[Any]:
    seen: set[str] = set()
    ordered: list[Any] = []
    for item in items:
        marker = item if isinstance(item, str) else repr(item)
        if not marker or marker in seen:
            continue
        seen.add(marker)
        ordered.append(item)
    return ordered


def _get_path_value(payload: dict[str, Any], path: str | None, default: Any = None) -> Any:
    if not path:
        return default
    current: Any = payload
    for segment in str(path).split("."):
        if isinstance(current, dict):
            if segment not in current:
                return default
            current = current[segment]
            continue
        if isinstance(current, list):
            try:
                index = int(segment)
            except ValueError:
                return default
            if index < 0 or index >= len(current):
                return default
            current = current[index]
            continue
        return default
    return default if current is None else current


def _coerce_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, _NUMERIC_TYPES):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _compare(left: Any, operator: str, right: Any) -> bool:
    op = operator.lower().strip()
    if op in {"exists", "present"}:
        return left is not None
    if op in {"not_exists", "missing"}:
        return left is None
    if op in {"truthy", "true"}:
        return bool(left)
    if op in {"falsy", "false"}:
        return not bool(left)

    if op in {"contains", "not_contains"}:
        if isinstance(left, str):
            result = str(right) in left
        elif isinstance(left, (list, tuple, set)):
            result = right in left
        else:
            result = False
        return result if op == "contains" else not result

    if op in {"in", "not_in"}:
        if isinstance(right, (list, tuple, set)):
            result = left in right
        elif isinstance(right, str):
            result = str(left) in right
        else:
            result = False
        return result if op == "in" else not result

    left_number = _coerce_number(left)
    right_number = _coerce_number(right)
    if left_number is not None and right_number is not None:
        if op in {"lt", "<"}:
            return left_number < right_number
        if op in {"lte", "<="}:
            return left_number <= right_number
        if op in {"gt", ">"}:
            return left_number > right_number
        if op in {"gte", ">="}:
            return left_number >= right_number
        if op in {"eq", "==", "equals"}:
            return left_number == right_number
        if op in {"ne", "!=", "not_equals"}:
            return left_number != right_number

    if op in {"lt", "<"}:
        return str(left) < str(right)
    if op in {"lte", "<="}:
        return str(left) <= str(right)
    if op in {"gt", ">"}:
        return str(left) > str(right)
    if op in {"gte", ">="}:
        return str(left) >= str(right)
    if op in {"eq", "==", "equals"}:
        return left == right
    if op in {"ne", "!=", "not_equals"}:
        return left != right
    return False


def _flatten_campaign_context(campaign_context: dict[str, Any] | None) -> dict[str, Any]:
    context = dict(campaign_context or {})
    spec = context.get("spec")
    if isinstance(spec, dict):
        for key, value in spec.items():
            context.setdefault(key, value)
    for key in ("hard_requirements", "platform_rules_context", "historical_context", "analysis_layers"):
        value = context.get(key)
        if isinstance(value, dict):
            context.setdefault(key, value)
    if isinstance(context.get("focus"), dict):
        focus = context["focus"]
        for key, value in focus.items():
            context.setdefault(key, value)
    return context


def _build_match_context(
    metrics: dict[str, Any],
    insights: list[AnalysisInsight] | None = None,
    campaign_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    context = dict(metrics)
    context["campaign_context"] = _flatten_campaign_context(campaign_context)
    context.update(_flatten_campaign_context(campaign_context))
    if not insights:
        return context

    context["insights"] = [insight.to_dict() for insight in insights]
    context["insight_dimensions"] = [insight.dimension for insight in insights]
    context["insight_summaries"] = [insight.summary for insight in insights]
    context["insight_sources"] = [insight.lobster_name for insight in insights]
    context["insight_action_types"] = _dedupe_keep_order(
        [action.action_type for insight in insights for action in insight.recommended_actions]
    )
    context["insight_rule_ids"] = _dedupe_keep_order(
        [
            rule_id
            for insight in insights
            for rule_id in list(insight.evidence.get("matched_rule_ids", []))
            if rule_id
        ]
    )
    return context


def _evaluate_condition(spec: dict[str, Any], context: dict[str, Any]) -> bool:
    if "all" in spec:
        children = spec.get("all", [])
        return all(_evaluate_condition(child, context) for child in children if isinstance(child, dict))
    if "any" in spec:
        children = spec.get("any", [])
        return any(_evaluate_condition(child, context) for child in children if isinstance(child, dict))
    if "not" in spec:
        child = spec.get("not")
        return not _evaluate_condition(child, context) if isinstance(child, dict) else True

    field = str(spec.get("field") or spec.get("metric") or spec.get("path") or "").strip()
    operator = str(spec.get("op") or spec.get("operator") or "eq").strip().lower()
    if not field:
        return False

    left = _get_path_value(context, field)
    if "value_ref" in spec:
        right = _get_path_value(context, str(spec.get("value_ref")), spec.get("default"))
    elif "value_from" in spec:
        right = _get_path_value(context, str(spec.get("value_from")), spec.get("default"))
    else:
        right = spec.get("value", spec.get("expected"))
    return _compare(left, operator, right)


def build_matcher(spec: dict[str, Any] | None) -> MetricMatcher:
    normalized = spec or {}

    def _matcher(
        metrics: dict[str, Any],
        insights: list[AnalysisInsight] | None = None,
        campaign_context: dict[str, Any] | None = None,
    ) -> bool:
        context = _build_match_context(metrics, insights, campaign_context)
        return _evaluate_condition(normalized, context)

    return _matcher


@dataclass(slots=True)
class RuleHit:
    rule_id: str
    summary: str
    priority: int
    actions: list[dict[str, Any]] = field(default_factory=list)
    description: str = ""
    priority_dimensions: list[str] = field(default_factory=list)
    action_priority_types: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    scope: str = SCOPE_COMMON


@dataclass(slots=True)
class SingleRule:
    rule_id: str
    dimension: str
    priority: int
    description: str
    summary_template: str
    action: dict[str, Any] | None
    matcher: MetricMatcher
    scope: str = SCOPE_COMMON

    def evaluate(self, metrics: dict[str, Any], campaign_context: dict[str, Any] | None = None) -> RuleHit | None:
        if not self.matcher(metrics, None, campaign_context):
            return None
        actions: list[dict[str, Any]] = []
        if self.action is not None:
            actions.append(_resolve_templates(dict(self.action), metrics))
        return RuleHit(
            rule_id=self.rule_id,
            summary=_format_template(self.summary_template, metrics),
            priority=self.priority,
            actions=actions,
            description=self.description,
            priority_dimensions=[self.dimension],
            action_priority_types=[str(self.action.get("action_type", ""))] if self.action else [],
            evidence={"dimension": self.dimension, "scope": self.scope},
            scope=self.scope,
        )


@dataclass(slots=True)
class CrossRule:
    rule_id: str
    priority: int
    description: str
    summary_template: str
    actions: list[dict[str, Any]]
    matcher: CrossMatcher
    priority_dimensions: list[str] = field(default_factory=list)
    action_priority_types: list[str] = field(default_factory=list)
    scope: str = SCOPE_COMMON

    def evaluate(
        self,
        metrics: dict[str, Any],
        insights: list[AnalysisInsight],
        campaign_context: dict[str, Any] | None = None,
    ) -> RuleHit | None:
        if not self.matcher(metrics, insights, campaign_context):
            return None
        return RuleHit(
            rule_id=self.rule_id,
            summary=_format_template(self.summary_template, metrics),
            priority=self.priority,
            actions=[_resolve_templates(dict(item), metrics) for item in self.actions],
            description=self.description,
            priority_dimensions=list(self.priority_dimensions),
            action_priority_types=list(self.action_priority_types),
            evidence={"channel_metrics": dict(metrics), "scope": self.scope},
            scope=self.scope,
        )


def build_action(
    *,
    action_type: str,
    title: str,
    payload: dict[str, Any],
    risk: str = "medium",
    why: str = "",
) -> dict[str, Any]:
    return {
        "action_type": action_type,
        "title": title,
        "payload": dict(payload),
        "risk": risk,
        "why": why,
    }


def merge_thresholds(*threshold_maps: dict[str, Any] | None) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for threshold_map in threshold_maps:
        if not isinstance(threshold_map, dict):
            continue
        for key, value in threshold_map.items():
            if value is None:
                continue
            merged[key] = value
    return merged


def _build_rule_common_fields(spec: dict[str, Any], *, scope: str) -> dict[str, Any]:
    return {
        "rule_id": str(spec["rule_id"]),
        "priority": int(spec.get("priority", 100)),
        "description": str(spec.get("description", "")),
        "scope": normalize_scope(scope),
    }


def build_single_rule_from_spec(spec: dict[str, Any], *, scope: str) -> SingleRule:
    payload = _build_rule_common_fields(spec, scope=scope)
    matcher = build_matcher(spec.get("matcher", {}))
    action = spec.get("action")
    if action is not None and not isinstance(action, dict):
        raise TypeError(f"Invalid single rule action for {payload['rule_id']}")
    return SingleRule(
        rule_id=payload["rule_id"],
        dimension=str(spec.get("dimension", "")),
        priority=payload["priority"],
        description=payload["description"],
        summary_template=str(spec.get("summary_template", "")),
        action=dict(action) if action is not None else None,
        matcher=matcher,
        scope=payload["scope"],
    )


def build_cross_rule_from_spec(spec: dict[str, Any], *, scope: str) -> CrossRule:
    payload = _build_rule_common_fields(spec, scope=scope)
    matcher = build_matcher(spec.get("matcher", {}))
    actions = spec.get("actions", [])
    if not isinstance(actions, list):
        raise TypeError(f"Invalid cross rule actions for {payload['rule_id']}")
    return CrossRule(
        rule_id=payload["rule_id"],
        priority=payload["priority"],
        description=payload["description"],
        summary_template=str(spec.get("summary_template", "")),
        actions=[dict(item) for item in actions if isinstance(item, dict)],
        matcher=matcher,
        priority_dimensions=[str(item) for item in spec.get("priority_dimensions", [])],
        action_priority_types=[str(item) for item in spec.get("action_priority_types", [])],
        scope=payload["scope"],
    )
