from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.models import AnalysisInsight, ProposedAction
from lobster_orchestrator.core.rulesets import describe_rules, get_cross_rules, get_rulebook, get_single_rules, get_thresholds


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


def _action_from_dict(channel: str, source_lobster: str, data: dict[str, Any]) -> ProposedAction:
    return ProposedAction(
        channel=channel,
        source_lobster=source_lobster,
        action_type=data["action_type"],
        title=data["title"],
        payload=dict(data.get("payload", {})),
        risk=data.get("risk", "medium"),
        why=data.get("why", ""),
    )


def _build_metrics_evidence(metrics: dict[str, Any], command_text: str, dimension: str) -> dict[str, Any]:
    return {
        "dimension": dimension,
        "impressions": metrics.get("impressions"),
        "target_impressions": metrics.get("target_impressions"),
        "roi": metrics.get("roi"),
        "target_roi": metrics.get("target_roi"),
        "cpc": metrics.get("cpc"),
        "target_cpc": metrics.get("target_cpc"),
        "ctr": metrics.get("ctr"),
        "target_ctr": metrics.get("target_ctr"),
        "cpa": metrics.get("cpa"),
        "target_cpa": metrics.get("target_cpa"),
        "conversion_rate": metrics.get("conversion_rate"),
        "target_conversion_rate": metrics.get("target_conversion_rate"),
        "frequency": metrics.get("frequency"),
        "target_frequency": metrics.get("target_frequency"),
        "offhour_spend_ratio": metrics.get("offhour_spend_ratio"),
        "target_offhour_spend_ratio": metrics.get("target_offhour_spend_ratio"),
        "overlap_rate": metrics.get("overlap_rate"),
        "target_overlap_rate": metrics.get("target_overlap_rate"),
        "spend_drop_rate": metrics.get("spend_drop_rate"),
        "target_spend_drop_rate": metrics.get("target_spend_drop_rate"),
        "learning_status": metrics.get("learning_status"),
        "budget_utilization": metrics.get("budget_utilization"),
        "command_text": command_text,
    }


def _evaluate_single_rules(
    *,
    channel: str,
    dimension: str,
    metrics: dict[str, Any],
    lobster_name: str,
    command_text: str,
    campaign_context: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    hits = []
    for rule in get_single_rules(channel):
        if rule.dimension != dimension:
            continue
        hit = rule.evaluate(metrics, campaign_context=campaign_context)
        if hit is None:
            continue
        hits.append(hit)
    hits.sort(key=lambda item: (0 if item.scope == "platform" else 1, item.priority, item.rule_id))
    return [
        {
            "rule_id": hit.rule_id,
            "summary": hit.summary,
            "priority": hit.priority,
            "description": hit.description,
            "scope": hit.scope,
            "priority_dimensions": list(hit.priority_dimensions),
            "action_priority_types": list(hit.action_priority_types),
            "actions": list(hit.actions),
            "evidence": dict(hit.evidence),
        }
        for hit in hits
    ]


def build_baseline_insight(
    *,
    channel: str,
    lobster_name: str,
    dimension: str,
    metrics: dict,
    command_text: str,
    campaign_context: dict[str, Any] | None = None,
) -> AnalysisInsight:
    rule_hits = _evaluate_single_rules(
        channel=channel,
        dimension=dimension,
        metrics=metrics,
        lobster_name=lobster_name,
        command_text=command_text,
        campaign_context=campaign_context,
    )
    if rule_hits:
        primary_hit = rule_hits[0]
        summary = str(primary_hit["summary"])
        actions = [_action_from_dict(channel, lobster_name, item) for hit in rule_hits for item in hit["actions"]]
    else:
        primary_hit = {
            "rule_id": "",
            "description": "",
            "priority_dimensions": [dimension],
            "action_priority_types": [],
            "actions": [],
        }
        summary = f"{dimension} 维度表现平稳"
        actions = []

    evidence = _build_metrics_evidence(metrics, command_text, dimension)
    evidence["rule_hits"] = rule_hits
    evidence["matched_rule_ids"] = [hit["rule_id"] for hit in rule_hits]
    evidence["matched_rule_descriptions"] = [hit["description"] for hit in rule_hits]
    evidence["priority_dimensions"] = list(primary_hit.get("priority_dimensions", [dimension]))
    evidence["action_priority_types"] = list(primary_hit.get("action_priority_types", []))

    return AnalysisInsight(
        channel=channel,
        lobster_name=lobster_name,
        dimension=dimension,
        summary=summary,
        evidence=evidence,
        recommended_actions=actions,
    )


def _evaluate_cross_rules(
    *,
    channel: str,
    insights: list[AnalysisInsight],
    metrics: dict[str, Any],
    campaign_context: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    hits = []
    for rule in get_cross_rules(channel):
        hit = rule.evaluate(metrics, insights, campaign_context)
        if hit is None:
            continue
        hits.append(hit)
    hits.sort(key=lambda item: (0 if item.scope == "platform" else 1, item.priority, item.rule_id))
    return [
        {
            "rule_id": hit.rule_id,
            "summary": hit.summary,
            "priority": hit.priority,
            "description": hit.description,
            "scope": hit.scope,
            "priority_dimensions": list(hit.priority_dimensions),
            "action_priority_types": list(hit.action_priority_types),
            "actions": list(hit.actions),
            "evidence": dict(hit.evidence),
        }
        for hit in hits
    ]


def build_cross_dimension_analysis(
    channel: str,
    insights: list[AnalysisInsight],
    metrics: dict[str, Any],
    campaign_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rule_hits = _evaluate_cross_rules(channel=channel, insights=insights, metrics=metrics, campaign_context=campaign_context)
    issue_dimensions = [item.dimension for item in insights if item.recommended_actions]
    priority_dimensions = _dedupe_keep_order(
        [dimension for hit in rule_hits for dimension in hit["priority_dimensions"]] + issue_dimensions
    )
    action_priority_types = _dedupe_keep_order([action_type for hit in rule_hits for action_type in hit["action_priority_types"]])
    combined_findings = [str(hit["summary"]) for hit in rule_hits]
    if not combined_findings and issue_dimensions:
        combined_findings = [item.summary for item in insights if item.recommended_actions]
    if not combined_findings:
        combined_findings = [f"{channel} 当前数据整体稳定，建议继续观察，暂不做激进调整。"]
    return {
        "channel": channel,
        "issue_dimensions": issue_dimensions,
        "priority_dimensions": priority_dimensions,
        "combined_findings": combined_findings,
        "action_priority_types": action_priority_types,
        "matched_rules": rule_hits,
        "rulebook": describe_rules(channel),
    }


def build_baseline_summary(
    channel: str,
    insights: list[AnalysisInsight],
    metrics: dict[str, Any],
    cross_dimension_analysis: dict[str, Any] | None = None,
) -> str:
    cross_dimension_analysis = cross_dimension_analysis or build_cross_dimension_analysis(channel, insights, metrics)
    combined_findings = list(cross_dimension_analysis.get("combined_findings", []))
    issue_dimensions = list(cross_dimension_analysis.get("issue_dimensions", []))
    priority_dimensions = list(cross_dimension_analysis.get("priority_dimensions", []))
    if not combined_findings:
        return f"{channel} 当前数据整体稳定，建议继续观察，暂不做激进调整。"
    primary = ", ".join(priority_dimensions[:3]) if priority_dimensions else ", ".join(issue_dimensions[:3])
    return f"{channel} 需要优先处理 {len(issue_dimensions)} 个问题，主链路：{primary}。 " + "；".join(combined_findings)


def rank_actions_by_cross_dimension_focus(actions: list[ProposedAction], cross_dimension_analysis: dict[str, Any]) -> list[ProposedAction]:
    priority_action_types = list(cross_dimension_analysis.get("action_priority_types", []))
    if not priority_action_types:
        return list(actions)
    rank_map = {action_type: index for index, action_type in enumerate(priority_action_types)}
    risk_rank = {"high": 0, "medium": 1, "low": 2}

    def _key(action: ProposedAction) -> tuple[int, int, str, str]:
        return (
            rank_map.get(action.action_type, len(rank_map)),
            risk_rank.get(action.risk, 1),
            action.title,
            action.action_id,
        )

    return sorted(actions, key=_key)


def dedupe_actions(insights: list[AnalysisInsight]) -> list[ProposedAction]:
    actions: list[ProposedAction] = []
    seen: set[tuple[str, str]] = set()
    for insight in insights:
        for action in insight.recommended_actions:
            key = (action.action_type, action.title)
            if key in seen:
                continue
            seen.add(key)
            actions.append(action)
    return actions


def build_rulebook_context(
    *,
    channel: str,
    dimension: str,
    metrics: dict[str, Any],
    insights: list[AnalysisInsight],
    command_text: str,
    campaign_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    single_rule_hits = _evaluate_single_rules(
        channel=channel,
        dimension=dimension,
        metrics=metrics,
        lobster_name="rulebook",
        command_text=command_text,
        campaign_context=campaign_context,
    )
    cross_analysis = build_cross_dimension_analysis(channel, insights, metrics, campaign_context=campaign_context)
    return {
        "channel": channel,
        "dimension": dimension,
        "thresholds": get_thresholds(channel),
        "single_rules": describe_rules(channel).get("single_rules", []),
        "cross_rules": describe_rules(channel).get("cross_rules", []),
        "campaign_context": dict(campaign_context or {}),
        "matched_single_rules": single_rule_hits,
        "matched_cross_rules": cross_analysis.get("matched_rules", []),
        "priority_dimensions": cross_analysis.get("priority_dimensions", []),
        "action_priority_types": cross_analysis.get("action_priority_types", []),
        "combined_findings": cross_analysis.get("combined_findings", []),
    }


def build_platform_rulebook_context(platforms: list[str] | str, campaign_context: dict[str, Any] | None = None) -> dict[str, Any]:
    platform_list = [platforms] if isinstance(platforms, str) else list(platforms or [])
    rulebooks: dict[str, Any] = {}
    for platform in platform_list:
        if not platform:
            continue
        rulebooks[platform] = {
            "thresholds": get_thresholds(platform),
            "single_rules": describe_rules(platform).get("single_rules", []),
            "cross_rules": describe_rules(platform).get("cross_rules", []),
            "rulebook": get_rulebook(platform),
        }
    return {
        "platforms": platform_list,
        "campaign_context": dict(campaign_context or {}),
        "rulebooks": rulebooks,
    }
