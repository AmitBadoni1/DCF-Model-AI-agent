from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from app.api.presenter import build_ui_payload
from app.chat.service import ChatWorkspaceService
from app.core.audit_log import append_jsonl_log
from app.export.excel import build_excel_workbook, export_filename
from app.pipeline import run_valuation
from app.workflow import plan_valuation_prompt


ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "web"
WORKSPACE = ChatWorkspaceService()


def _json_default(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


class DcfWebHandler(BaseHTTPRequestHandler):
    server_version = "TransparentDcfAi/0.1"

    def log_message(self, format: str, *args) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/index.html"}:
            self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            return
        if parsed.path == "/styles.css":
            self._send_file(STATIC_DIR / "styles.css", "text/css; charset=utf-8")
            return
        if parsed.path == "/app.js":
            self._send_file(STATIC_DIR / "app.js", "application/javascript; charset=utf-8")
            return
        if parsed.path == "/api/valuation":
            self._handle_valuation(parsed.query)
            return
        if parsed.path == "/api/workspace":
            self._send_json({"ok": True, "workspace": WORKSPACE.get_workspace()}, 200)
            return
        self.send_error(404, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/valuation/clarify":
            self._handle_prompt_clarification()
            return
        if parsed.path == "/api/valuation/run":
            self._handle_prompt_run()
            return
        if parsed.path == "/api/workspace/reset":
            self._handle_workspace_reset()
            return
        if parsed.path == "/api/chats/select":
            self._handle_chat_select()
            return
        if parsed.path == "/api/chats/message":
            self._handle_chat_message()
            return
        if parsed.path == "/api/chats/restore":
            self._handle_chat_restore()
            return
        if parsed.path == "/api/chats/model":
            self._handle_model_update()
            return
        if parsed.path == "/api/export/excel":
            self._handle_excel_export()
            return
        self.send_error(404, "Not found")

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _handle_valuation(self, query: str) -> None:
        params = parse_qs(query)
        ticker = params.get("ticker", ["SAMPLE"])[0].strip().upper() or "SAMPLE"
        provider = params.get("provider", ["auto"])[0].strip().lower() or "auto"
        style = params.get("style", ["base"])[0].strip().lower() or "base"
        projection_years_raw = params.get("projection_years", ["5"])[0]
        append_jsonl_log(
            "valuation_requests",
            {
                "event": "direct_valuation_request",
                "ticker": ticker,
                "provider": provider,
                "style": style,
                "projection_years": projection_years_raw,
            },
        )

        try:
            projection_years = max(1, min(10, int(projection_years_raw)))
            report = run_valuation(
                ticker=ticker,
                provider=provider,
                projection_years=projection_years,
                style=style,
            )
            payload = {
                "ok": True,
                "report": report,
                "ui": build_ui_payload(report),
            }
            self._send_json(payload, 200)
        except Exception as exc:
            self._send_json(
                {
                    "ok": False,
                    "error": str(exc),
                    "hint": "Use provider=sample for offline demo data, or install yfinance and use provider=yahoo for public company data.",
                },
                400,
            )

    def _handle_prompt_clarification(self) -> None:
        payload = self._read_json()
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
        self._send_json(
            {
                "ok": True,
                "workflow": plan,
            },
            200,
        )

    def _handle_prompt_run(self) -> None:
        payload = self._read_json()
        prompt = str(payload.get("prompt") or "").strip()
        answers = payload.get("answers") or {}
        plan = plan_valuation_prompt(prompt, answers)
        if plan.status != "ready":
            self._send_json(
                {
                    "ok": False,
                    "error": "More clarification is required before the valuation can run.",
                    "workflow": plan,
                },
                400,
            )
            return

        try:
            created = WORKSPACE.create_chat_from_prompt(prompt, answers)
            workspace = created["workspace"]
            active_chat = workspace["active_chat"]
            self._send_json(
                {
                    "ok": True,
                    "workflow": plan,
                    "workspace": workspace,
                    "report": active_chat["current_run"]["report"],
                    "ui": active_chat["current_run"]["ui"],
                },
                200,
            )
        except Exception as exc:
            self._send_json(
                {
                    "ok": False,
                    "error": str(exc),
                    "hint": "Use sample/demo wording for offline data, or provide a public company ticker to use Yahoo Finance.",
                    "workflow": plan,
                },
                400,
            )

    def _handle_chat_select(self) -> None:
        payload = self._read_json()
        chat_id = str(payload.get("chat_id") or "")
        workspace = WORKSPACE.select_chat(chat_id)
        self._send_json({"ok": True, "workspace": workspace}, 200)

    def _handle_chat_message(self) -> None:
        payload = self._read_json()
        chat_id = str(payload.get("chat_id") or "")
        message = str(payload.get("message") or "").strip()
        workspace = WORKSPACE.chat_follow_up(chat_id, message)
        self._send_json({"ok": True, "workspace": workspace}, 200)

    def _handle_chat_restore(self) -> None:
        payload = self._read_json()
        chat_id = str(payload.get("chat_id") or "")
        checkpoint_id = str(payload.get("checkpoint_id") or "")
        workspace = WORKSPACE.restore_checkpoint(chat_id, checkpoint_id)
        self._send_json({"ok": True, "workspace": workspace}, 200)

    def _handle_model_update(self) -> None:
        payload = self._read_json()
        chat_id = str(payload.get("chat_id") or "")
        overrides = payload.get("overrides") or {}
        workspace = WORKSPACE.update_model_controls(chat_id, overrides)
        self._send_json({"ok": True, "workspace": workspace}, 200)

    def _handle_workspace_reset(self) -> None:
        workspace = WORKSPACE.reset_workspace()
        self._send_json({"ok": True, "workspace": workspace}, 200)

    def _handle_excel_export(self) -> None:
        payload = self._read_json()
        ui = payload.get("ui") or {}
        if not ui:
            self._send_json({"ok": False, "error": "No valuation payload was provided for export."}, 400)
            return
        try:
            data = build_excel_workbook(ui)
            filename = export_filename(ui)
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, 500)

    def _send_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self.send_error(404, "File not found")
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, payload, status: int) -> None:
        data = json.dumps(payload, default=_json_default).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), DcfWebHandler)
    print(f"Transparent DCF AI running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run()
