from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from lobster_orchestrator.core.rulesets.common import (
    CrossRule,
    SingleRule,
    build_cross_rule_from_spec,
    build_single_rule_from_spec,
    merge_thresholds,
    scope_label,
    scope_rank,
)

SUPPORTED_PLATFORMS = ("douyin", "kuaishou", "wechat_video")

RULESET_FILENAMES = {
    "single": ("common_single_rules.json", "platform_single_rules.json"),
    "cross": ("common_cross_rules.json", "platform_cross_rules.json"),
}


def _ruleset_dir(platform: str) -> Path:
    if platform not in SUPPORTED_PLATFORMS:
        raise KeyError(f"Unsupported platform rulebook: {platform}")
    return Path(__file__).resolve().parent / platform


@lru_cache(maxsize=None)
def _load_json(path: str) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Rulebook file not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Invalid rulebook payload in {file_path}")
    return payload


def _load_rulebook_file(platform: str, filename: str) -> dict[str, Any]:
    return _load_json(str(_ruleset_dir(platform) / filename))


def _load_rulebook_payloads(platform: str, kind: str) -> list[dict[str, Any]]:
    if kind not in RULESET_FILENAMES:
        raise KeyError(f"Unsupported rulebook kind: {kind}")
    filenames = RULESET_FILENAMES[kind]
    return [_load_rulebook_file(platform, filename) for filename in filenames]


def _build_rules(platform: str, kind: str) -> list[SingleRule] | list[CrossRule]:
    payloads = _load_rulebook_payloads(platform, kind)
    rules: list[SingleRule] | list[CrossRule] = []
    for payload in payloads:
        scope = str(payload.get("scope", "common"))
        for rule_spec in payload.get("rules", []):
            if not isinstance(rule_spec, dict):
                continue
            if kind == "single":
                rules.append(build_single_rule_from_spec(rule_spec, scope=scope))
            else:
                rules.append(build_cross_rule_from_spec(rule_spec, scope=scope))
    rules.sort(key=lambda item: (scope_rank(getattr(item, "scope", "common")), item.priority, item.rule_id))
    return rules


def _collect_thresholds(platform: str) -> dict[str, Any]:
    payloads = _load_rulebook_payloads(platform, "single") + _load_rulebook_payloads(platform, "cross")
    return merge_thresholds(*(payload.get("thresholds", {}) for payload in payloads))


def _serialize_single_rule(rule: SingleRule) -> dict[str, Any]:
    action_payload = dict(rule.action or {})
    return {
        "rule_id": rule.rule_id,
        "dimension": rule.dimension,
        "priority": rule.priority,
        "description": rule.description,
        "summary_template": rule.summary_template,
        "action_type": action_payload.get("action_type", ""),
        "action_title": action_payload.get("title", ""),
        "action_payload": dict(action_payload.get("payload", {})),
        "risk": action_payload.get("risk", "medium"),
        "why": action_payload.get("why", ""),
        "scope": rule.scope,
    }


def _serialize_cross_rule(rule: CrossRule) -> dict[str, Any]:
    return {
        "rule_id": rule.rule_id,
        "priority": rule.priority,
        "description": rule.description,
        "summary_template": rule.summary_template,
        "actions": [dict(item) for item in rule.actions],
        "priority_dimensions": list(rule.priority_dimensions),
        "action_priority_types": list(rule.action_priority_types),
        "scope": rule.scope,
    }


@lru_cache(maxsize=None)
def get_single_rules(platform: str) -> list[SingleRule]:
    return list(_build_rules(platform, "single"))


@lru_cache(maxsize=None)
def get_cross_rules(platform: str) -> list[CrossRule]:
    return list(_build_rules(platform, "cross"))


@lru_cache(maxsize=None)
def get_thresholds(platform: str) -> dict[str, Any]:
    return _collect_thresholds(platform)


@lru_cache(maxsize=None)
def get_rulebook(platform: str) -> dict[str, Any]:
    single_rules = get_single_rules(platform)
    cross_rules = get_cross_rules(platform)
    return {
        "platform": platform,
        "thresholds": get_thresholds(platform),
        "single_rules": [_serialize_single_rule(rule) for rule in single_rules],
        "cross_rules": [_serialize_cross_rule(rule) for rule in cross_rules],
        "single_rule_descriptions": [f"[{scope_label(rule.scope)}] {rule.description}" for rule in single_rules],
        "cross_rule_descriptions": [f"[{scope_label(rule.scope)}] {rule.description}" for rule in cross_rules],
    }


def describe_rules(platform: str) -> dict[str, list[str]]:
    single_rules = get_single_rules(platform)
    cross_rules = get_cross_rules(platform)
    return {
        "single_rules": [f"[{scope_label(rule.scope)}] {rule.description}" for rule in single_rules],
        "cross_rules": [f"[{scope_label(rule.scope)}] {rule.description}" for rule in cross_rules],
    }
