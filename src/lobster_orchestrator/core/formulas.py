from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_divide(numerator: Any, denominator: Any, precision: int = 6) -> float | None:
    left = _safe_float(numerator)
    right = _safe_float(denominator)
    if left is None or right in (None, 0.0):
        return None
    return round(left / right, precision)


@dataclass(slots=True)
class FormulaSnapshot:
    impressions: int | None
    clicks: int | None
    spend: float | None
    conversions: int | None
    revenue: float | None
    budget: float | None
    ctr: float | None
    cpc: float | None
    cvr: float | None
    cpa: float | None
    roi: float | None
    budget_utilization: float | None
    frequency: float | None
    overlap_rate: float | None
    offhour_spend_ratio: float | None
    spend_drop_rate: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_formula_snapshot(metrics: dict[str, Any]) -> FormulaSnapshot:
    impressions = int(metrics.get("impressions") or 0) or None
    clicks = int(metrics.get("clicks") or 0) or None
    spend = _safe_float(metrics.get("spend"))
    conversions = int(metrics.get("conversions") or 0) or None
    revenue = _safe_float(metrics.get("revenue"))
    budget = _safe_float(metrics.get("budget"))
    ctr = _safe_float(metrics.get("ctr")) or _safe_divide(clicks, impressions)
    cpc = _safe_float(metrics.get("cpc")) or _safe_divide(spend, clicks)
    cvr = _safe_float(metrics.get("conversion_rate")) or _safe_divide(conversions, clicks)
    cpa = _safe_float(metrics.get("cpa")) or _safe_divide(spend, conversions)
    roi = _safe_float(metrics.get("roi")) or _safe_divide(revenue, spend)
    budget_utilization = _safe_float(metrics.get("budget_utilization")) or _safe_divide(spend, budget)
    frequency = _safe_float(metrics.get("frequency"))
    overlap_rate = _safe_float(metrics.get("overlap_rate"))
    offhour_spend_ratio = _safe_float(metrics.get("offhour_spend_ratio"))
    spend_drop_rate = _safe_float(metrics.get("spend_drop_rate"))
    return FormulaSnapshot(
        impressions=impressions,
        clicks=clicks,
        spend=spend,
        conversions=conversions,
        revenue=revenue,
        budget=budget,
        ctr=ctr,
        cpc=cpc,
        cvr=cvr,
        cpa=cpa,
        roi=roi,
        budget_utilization=budget_utilization,
        frequency=frequency,
        overlap_rate=overlap_rate,
        offhour_spend_ratio=offhour_spend_ratio,
        spend_drop_rate=spend_drop_rate,
    )


def build_formula_signals(snapshot: FormulaSnapshot, targets: dict[str, Any] | None = None) -> list[str]:
    targets = targets or {}
    signals: list[str] = []

    def _mark(field: str, actual: float | None, target: float | None) -> None:
        if actual is None or target is None:
            return
        gap = actual - target
        if field in {"ctr", "cvr", "roi", "budget_utilization"}:
            signals.append(f"{field}:{actual:.4f}|target:{target:.4f}|gap:{gap:+.4f}")
        else:
            signals.append(f"{field}:{actual:.4f}|target:{target:.4f}|gap:{gap:+.4f}")

    _mark("ctr", snapshot.ctr, _safe_float(targets.get("target_ctr")))
    _mark("cpc", snapshot.cpc, _safe_float(targets.get("target_cpc")))
    _mark("cvr", snapshot.cvr, _safe_float(targets.get("target_conversion_rate")))
    _mark("cpa", snapshot.cpa, _safe_float(targets.get("target_cpa")))
    _mark("roi", snapshot.roi, _safe_float(targets.get("target_roi")))
    _mark("frequency", snapshot.frequency, _safe_float(targets.get("target_frequency")))
    _mark("overlap_rate", snapshot.overlap_rate, _safe_float(targets.get("target_overlap_rate")))
    _mark("offhour_spend_ratio", snapshot.offhour_spend_ratio, _safe_float(targets.get("target_offhour_spend_ratio")))
    _mark("budget_utilization", snapshot.budget_utilization, 0.85)
    if snapshot.spend_drop_rate is not None:
        signals.append(f"spend_drop_rate:{snapshot.spend_drop_rate:.4f}")
    return signals


def build_formula_context(metrics: dict[str, Any], targets: dict[str, Any] | None = None) -> dict[str, Any]:
    snapshot = build_formula_snapshot(metrics)
    signals = build_formula_signals(snapshot, targets=targets)
    return {
        "snapshot": snapshot.to_dict(),
        "signals": signals,
        "derived_metrics": {
            "ctr": snapshot.ctr,
            "cpc": snapshot.cpc,
            "cvr": snapshot.cvr,
            "cpa": snapshot.cpa,
            "roi": snapshot.roi,
            "budget_utilization": snapshot.budget_utilization,
        },
    }
