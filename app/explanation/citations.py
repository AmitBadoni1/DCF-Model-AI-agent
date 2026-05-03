from __future__ import annotations

from app.data.models import SourceReference


def citation_label(source: SourceReference | None) -> str:
    if source is None:
        return "No source"
    if source.url:
        return f"{source.name} ({source.url})"
    return source.name

