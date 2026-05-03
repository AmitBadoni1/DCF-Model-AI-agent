from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from app.api.presenter import build_ui_payload
from app.chat.service import ChatWorkspaceService
from app.core.audit_log import append_jsonl_log
from app.export.excel import build_excel_workbook, export_filename
from app.pipeline import run_valuation
from app.workflow import plan_valuation_prompt

try:
    from fastapi import Body, FastAPI
    from fastapi.encoders import jsonable_encoder
    from fastapi.responses import FileResponse, JSONResponse, Response
except ImportError as exc:  # pragma: no cover - FastAPI is a deployment dependency.
    raise RuntimeError("Install FastAPI dependencies before serving the web app.") from exc


ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "web"
WORKSPACE = ChatWorkspaceService()


def _json_default(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _json_response(payload: Any, status_code: int = 200) -> JSONResponse:
    return JSONResponse(jsonable_encoder(payload), status_code=status_code)


app = FastAPI(title="Transparent DCF AI")


@app.get("/")
@app.get("/index.html")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html; charset=utf-8")


@app.get("/styles.css")
def styles() -> FileResponse:
    return FileResponse(STATIC_DIR / "styles.css", media_type="text/css; charset=utf-8")


@app.get("/app.js")
def script() -> FileResponse:
    return FileResponse(STATIC_DIR / "app.js", media_type="application/javascript; charset=utf-8")


@app.get("/api/valuation")
def get_valuation(
    ticker: str = "SAMPLE",
    provider: str = "auto",
    style: str = "base",
    projection_years: int = 5,
) -> JSONResponse:
    ticker = ticker.strip().upper() or "SAMPLE"
    provider = provider.strip().lower() or "auto"
    style = style.strip().lower() or "base"
    append_jsonl_log(
        "valuation_requests",
        {
            "event": "direct_valuation_request",
            "ticker": ticker,
            "provider": provider,
            "style": style,
            "projection_years": projection_years,
        },
    )
    try:
        years = max(1, min(10, int(projection_years)))
        report = run_valuation(ticker=ticker, provider=provider, projection_years=years, style=style)
        return _json_response({"ok": True, "report": report, "ui": build_ui_payload(report)})
    except Exception as exc:
        return _json_response(
            {
                "ok": False,
                "error": str(exc),
                "hint": "Use provider=sample for offline demo data, or install yfinance and use provider=yahoo for public company data.",
            },
            400,
        )


@app.get("/api/workspace")
def get_workspace() -> JSONResponse:
    return _json_response({"ok": True, "workspace": WORKSPACE.get_workspace()})


@app.post("/api/valuation/clarify")
def post_prompt_clarification(payload: dict = Body(default={})) -> JSONResponse:
    prompt = str(payload.get("prompt") or "").strip()
    answers = payload.get("answers") or {}
    plan = plan_valuation_prompt(prompt, answers)
    append_jsonl_log(
        "valuation_requests",
        {
            "event": "prompt_run_request",
            "ticker": plan.request.ticker,
            "provider": plan.request.provider,
            "status": plan.status,
            "prompt": prompt,
        },
    )
    return _json_response({"ok": True, "workflow": plan})


@app.post("/api/valuation/run")
def post_prompt_run(payload: dict = Body(default={})) -> JSONResponse:
    prompt = str(payload.get("prompt") or "").strip()
    answers = payload.get("answers") or {}
    plan = plan_valuation_prompt(prompt, answers)
    if plan.status != "ready":
        return _json_response(
            {
                "ok": False,
                "error": "More clarification is required before the valuation can run.",
                "workflow": plan,
            },
            400,
        )
    try:
        created = WORKSPACE.create_chat_from_prompt(prompt, answers)
        workspace = created["workspace"]
        active_chat = workspace["active_chat"]
        return _json_response(
            {
                "ok": True,
                "workflow": plan,
                "workspace": workspace,
                "report": active_chat["current_run"]["report"],
                "ui": active_chat["current_run"]["ui"],
            }
        )
    except Exception as exc:
        return _json_response(
            {
                "ok": False,
                "error": str(exc),
                "hint": "Use sample/demo wording for offline data, or provide a public company ticker to use Yahoo Finance.",
                "workflow": plan,
            },
            400,
        )


@app.post("/api/workspace/reset")
def post_workspace_reset() -> JSONResponse:
    return _json_response({"ok": True, "workspace": WORKSPACE.reset_workspace()})


@app.post("/api/chats/select")
def post_chat_select(payload: dict = Body(default={})) -> JSONResponse:
    workspace = WORKSPACE.select_chat(str(payload.get("chat_id") or ""))
    return _json_response({"ok": True, "workspace": workspace})


@app.post("/api/chats/message")
def post_chat_message(payload: dict = Body(default={})) -> JSONResponse:
    workspace = WORKSPACE.chat_follow_up(str(payload.get("chat_id") or ""), str(payload.get("message") or "").strip())
    return _json_response({"ok": True, "workspace": workspace})


@app.post("/api/chats/restore")
def post_chat_restore(payload: dict = Body(default={})) -> JSONResponse:
    workspace = WORKSPACE.restore_checkpoint(
        str(payload.get("chat_id") or ""),
        str(payload.get("checkpoint_id") or ""),
    )
    return _json_response({"ok": True, "workspace": workspace})


@app.post("/api/chats/model")
def post_model_update(payload: dict = Body(default={})) -> JSONResponse:
    workspace = WORKSPACE.update_model_controls(
        str(payload.get("chat_id") or ""),
        payload.get("overrides") or {},
    )
    return _json_response({"ok": True, "workspace": workspace})


@app.post("/api/export/excel")
def post_excel_export(payload: dict = Body(default={})) -> Response:
    ui = payload.get("ui") or {}
    if not ui:
        return _json_response({"ok": False, "error": "No valuation payload was provided for export."}, 400)
    try:
        data = build_excel_workbook(ui)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{export_filename(ui)}"'},
        )
    except Exception as exc:
        return _json_response({"ok": False, "error": str(exc)}, 500)


def dumps_for_local_server(payload: Any) -> bytes:
    return json.dumps(payload, default=_json_default).encode("utf-8")
