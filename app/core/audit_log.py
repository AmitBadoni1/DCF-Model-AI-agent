from __future__ import annotations

from datetime import datetime, timezone
import json

from app.core.config import settings


def append_jsonl_log(name: str, payload: dict) -> None:
    log_dir = settings.data_cache_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **payload,
    }
    with (log_dir / f"{name}.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
