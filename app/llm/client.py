from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import settings
from app.llm.guardrails import FORBIDDEN_EXPLANATION_INSTRUCTIONS


class LlmError(Exception):
    """Raised when the LLM request fails."""


@dataclass(frozen=True)
class GroundedChatResult:
    action: str
    answer: str
    overrides: dict[str, float | int]


class LlmClient:
    api_url = "https://api.openai.com/v1/responses"

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key or settings.openai_api_key
        self.model = model or settings.openai_chat_model

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            raise LlmError("OPENAI_API_KEY is not configured.")

        request = Request(
            self.api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=45) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise LlmError(f"OpenAI API error: {detail or exc.reason}") from exc
        except URLError as exc:
            raise LlmError(f"OpenAI API connection failed: {exc.reason}") from exc

    def _extract_text(self, payload: dict[str, Any]) -> str:
        if "output_text" in payload and payload["output_text"]:
            return str(payload["output_text"])
        parts: list[str] = []
        for item in payload.get("output", []):
            for content in item.get("content", []):
                text = content.get("text")
                if text:
                    parts.append(text)
        return "".join(parts).strip()

    def grounded_chat(
        self,
        *,
        message: str,
        workflow: dict,
        run_payload: dict,
        recent_messages: list[dict],
    ) -> GroundedChatResult:
        developer_prompt = (
            "You are a financial valuation copilot embedded in a DCF app. "
            "Your job is to answer questions grounded only in the provided workflow, assumptions, results, and chat history, "
            "or suggest model changes when the user is clearly asking to change assumptions. "
            "Never invent unsupported figures or sources. "
            + " ".join(FORBIDDEN_EXPLANATION_INSTRUCTIONS)
            + " "
            "Return strict JSON with keys: action, answer, overrides. "
            "Valid actions are 'answer', 'model_change', or 'clarify'. "
            "Use 'answer' for plain questions like asking about assumptions, sources, or how numbers were derived. "
            "Use 'model_change' only if the user is actually changing the model. "
            "Use 'clarify' if the user wants a model change but has not given enough information. "
            "Keep overrides to supported numeric fields only: revenue_growth_first_year, ebit_margin, tax_rate, reinvestment_rate, wacc, terminal_growth_rate, beta, risk_free_rate, equity_risk_premium, pre_tax_cost_of_debt, projection_years. "
            "Percent-like fields should be returned as ratios, e.g. 0.12 for 12 percent."
        )

        user_payload = {
            "user_message": message,
            "workflow": workflow,
            "current_run": run_payload,
            "recent_messages": recent_messages[-8:],
        }

        response = self._post(
            {
                "model": self.model,
                "input": [
                    {"role": "developer", "content": developer_prompt},
                    {"role": "user", "content": json.dumps(user_payload)},
                ],
                "text": {"verbosity": "medium"},
            }
        )
        text = self._extract_text(response)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LlmError(f"Model did not return valid JSON: {text}") from exc

        return GroundedChatResult(
            action=str(parsed.get("action") or "answer"),
            answer=str(parsed.get("answer") or "").strip(),
            overrides=parsed.get("overrides") or {},
        )
