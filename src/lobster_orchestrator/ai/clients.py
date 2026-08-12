from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any
from urllib import request

from lobster_orchestrator.core.models import AnalysisInsight, ProposedAction


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


@dataclass(slots=True)
class BaseAIClient:
    provider: str
    model: str

    def analyze_lobster(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline: AnalysisInsight,
    ) -> dict[str, Any]:
        raise NotImplementedError

    def summarize_channel(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline_summary: str,
    ) -> dict[str, Any]:
        raise NotImplementedError

    def plan_actions(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline_actions: list[ProposedAction],
    ) -> dict[str, Any]:
        raise NotImplementedError

    def route_intent(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline: Any,
    ) -> dict[str, Any]:
        raise NotImplementedError


class MockAIClient(BaseAIClient):
    def __init__(self) -> None:
        super().__init__(provider="mock", model="lobster-rule-engine")

    def analyze_lobster(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline: AnalysisInsight,
    ) -> dict[str, Any]:
        return {
            "summary": baseline.summary,
            "reasoning": (
                f"{lobster_name} 使用提示词 {prompt_id} 完成分析，"
                "当前处于 mock AI 模式，结果由规则引擎兜底生成。"
            ),
            "recommended_actions": [item.to_dict() for item in baseline.recommended_actions],
        }

    def summarize_channel(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline_summary: str,
    ) -> dict[str, Any]:
        return {
            "summary": baseline_summary,
            "reasoning": f"{lobster_name} 在 mock AI 模式下直接使用规则汇总结论。",
        }

    def plan_actions(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline_actions: list[ProposedAction],
    ) -> dict[str, Any]:
        return {
            "actions": [item.to_dict() for item in baseline_actions],
            "reasoning": f"{lobster_name} 在 mock AI 模式下保留了规则引擎产出的动作集。",
        }

    def route_intent(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline: Any,
    ) -> dict[str, Any]:
        route_data = baseline.to_dict() if hasattr(baseline, "to_dict") else dict(payload.get("baseline", {}))
        route_data["route_source"] = "mock"
        route_data["reasoning"] = f"{lobster_name} 在 mock AI 模式下保留规则路由结果。"
        return route_data


class OpenAICompatibleClient(BaseAIClient):
    def __init__(self, api_key: str, base_url: str, model: str, timeout_seconds: int = 30) -> None:
        super().__init__(provider="openai-compatible", model=model)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def analyze_lobster(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline: AnalysisInsight,
    ) -> dict[str, Any]:
        return self._chat_json(
            system_prompt=prompt,
            task_payload={
                "task": "analysis",
                "lobster_name": lobster_name,
                "prompt_id": prompt_id,
                "payload": payload,
                "baseline": baseline.to_dict(),
                "response_contract": {
                    "summary": "string",
                    "reasoning": "string",
                    "recommended_actions": [
                        {
                            "action_type": "string",
                            "title": "string",
                            "risk": "low|medium|high",
                            "why": "string",
                            "payload": {},
                        }
                    ],
                },
            },
        )

    def summarize_channel(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline_summary: str,
    ) -> dict[str, Any]:
        return self._chat_json(
            system_prompt=prompt,
            task_payload={
                "task": "summary",
                "lobster_name": lobster_name,
                "prompt_id": prompt_id,
                "payload": payload,
                "baseline_summary": baseline_summary,
                "response_contract": {"summary": "string", "reasoning": "string"},
            },
        )

    def plan_actions(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline_actions: list[ProposedAction],
    ) -> dict[str, Any]:
        return self._chat_json(
            system_prompt=prompt,
            task_payload={
                "task": "operation_plan",
                "lobster_name": lobster_name,
                "prompt_id": prompt_id,
                "payload": payload,
                "baseline_actions": [item.to_dict() for item in baseline_actions],
                "response_contract": {
                    "actions": [
                        {
                            "action_type": "string",
                            "title": "string",
                            "risk": "low|medium|high",
                            "why": "string",
                            "payload": {},
                        }
                    ],
                    "reasoning": "string",
                },
            },
        )

    def route_intent(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline: Any,
    ) -> dict[str, Any]:
        return self._chat_json(
            system_prompt=prompt,
            task_payload={
                "task": "intent_route",
                "lobster_name": lobster_name,
                "prompt_id": prompt_id,
                "payload": payload,
                "baseline": baseline.to_dict() if hasattr(baseline, "to_dict") else dict(payload.get("baseline", {})),
                "response_contract": {
                    "intent": "string",
                    "operation_mode": "string",
                    "platforms": ["string"],
                    "required_skills": ["string"],
                    "required_actions": ["string"],
                    "need_sandbox": "boolean",
                    "need_approval": "boolean",
                    "can_execute": "boolean",
                    "needs_clarification": "boolean",
                    "clarification_fields": ["string"],
                    "confidence": "number",
                    "summary": "string",
                    "reasoning": "string",
                    "matched_keywords": ["string"],
                    "skill_plan": [
                        {
                            "skill": "string",
                            "priority": "number",
                            "reason": "string",
                        }
                    ],
                    "slots": {},
                },
            },
        )

    def _chat_json(self, system_prompt: str, task_payload: dict[str, Any]) -> dict[str, Any]:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        "只返回一个 JSON 对象，不要输出 markdown。"
                        "如果 payload 里存在 hard_requirements，请优先满足用户硬性要求，尤其是城市、时间窗、预算和目标成本。"
                        "如果 payload 里存在 platform_rules_context，请优先依据平台专属规则和通用规则进行判断和排序，平台专属优先。"
                        "如果 payload 里存在 historical_context，请优先依据同城市、同展会、同平台、全平台历史表现进行判断。"
                        "如果 payload 里存在 analysis_layers，请严格按分析层顺序处理。"
                        "如果 payload 里存在 campaign_context，请优先依据生命周期阶段、公式结果和自动巡检计划进行判断。"
                        "如果 payload 里存在 rulebook_context，请优先依据规则进行判断和排序。"
                        "规则没有覆盖的部分，再用你的理解补充。"
                        "如果规则和直觉冲突，以规则为准。"
                        + json.dumps(task_payload, ensure_ascii=False)
                    ),
                },
            ],
            "temperature": 0.2,
        }
        req = request.Request(
            url=f"{self.base_url}/chat/completions",
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            data=json.dumps(body).encode("utf-8"),
        )
        with request.urlopen(req, timeout=self.timeout_seconds) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        return _extract_json_object(content)


class FallbackAIClient(BaseAIClient):
    def __init__(self, primary: BaseAIClient, fallback: BaseAIClient) -> None:
        super().__init__(provider=primary.provider, model=primary.model)
        self.primary = primary
        self.fallback = fallback

    def analyze_lobster(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline: AnalysisInsight,
    ) -> dict[str, Any]:
        try:
            return self.primary.analyze_lobster(lobster_name, prompt_id, prompt, payload, baseline)
        except Exception:
            return self.fallback.analyze_lobster(lobster_name, prompt_id, prompt, payload, baseline)

    def summarize_channel(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline_summary: str,
    ) -> dict[str, Any]:
        try:
            return self.primary.summarize_channel(
                lobster_name,
                prompt_id,
                prompt,
                payload,
                baseline_summary,
            )
        except Exception:
            return self.fallback.summarize_channel(
                lobster_name,
                prompt_id,
                prompt,
                payload,
                baseline_summary,
            )

    def plan_actions(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline_actions: list[ProposedAction],
    ) -> dict[str, Any]:
        try:
            return self.primary.plan_actions(lobster_name, prompt_id, prompt, payload, baseline_actions)
        except Exception:
            return self.fallback.plan_actions(lobster_name, prompt_id, prompt, payload, baseline_actions)

    def route_intent(
        self,
        lobster_name: str,
        prompt_id: str,
        prompt: str,
        payload: dict[str, Any],
        baseline: Any,
    ) -> dict[str, Any]:
        try:
            return self.primary.route_intent(lobster_name, prompt_id, prompt, payload, baseline)
        except Exception:
            return self.fallback.route_intent(lobster_name, prompt_id, prompt, payload, baseline)


def build_ai_client() -> BaseAIClient:
    provider = os.getenv("LOBSTER_AI_PROVIDER", "mock").strip().lower()
    if provider == "openai":
        api_key = os.getenv("LOBSTER_OPENAI_API_KEY", "").strip()
        base_url = os.getenv("LOBSTER_OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
        model = os.getenv("LOBSTER_OPENAI_MODEL", "gpt-4.1-mini").strip()
        primary = OpenAICompatibleClient(api_key=api_key, base_url=base_url, model=model)
        return FallbackAIClient(primary=primary, fallback=MockAIClient())
    return MockAIClient()
