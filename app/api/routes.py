from __future__ import annotations

import json

from app.api.presenter import build_ui_payload
from app.pipeline import run_valuation
from app.reports.render_json import render_json
from app.workflow import plan_valuation_prompt


def valuation_payload(ticker: str = "SAMPLE", provider: str = "auto", projection_years: int = 5, style: str = "base") -> dict:
    report = run_valuation(ticker=ticker, provider=provider, projection_years=projection_years, style=style)
    payload = json.loads(render_json(report))
    payload["ui"] = build_ui_payload(report)
    return payload


try:
    from fastapi import APIRouter
    from fastapi import Body

    router = APIRouter()

    @router.get("/valuation/{ticker}")
    def get_valuation(ticker: str, provider: str = "auto", projection_years: int = 5, style: str = "base") -> dict:
        return valuation_payload(ticker, provider, projection_years, style)

    @router.post("/valuation/clarify")
    def post_clarification(payload: dict = Body(default={})):  # pragma: no cover - optional FastAPI surface
        prompt = str(payload.get("prompt") or "").strip()
        answers = payload.get("answers") or {}
        return json.loads(render_json(plan_valuation_prompt(prompt, answers)))

except ImportError:
    router = None
