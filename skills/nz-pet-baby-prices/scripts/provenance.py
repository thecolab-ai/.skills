"""Provenance and JSON error envelope for this skill (see docs/contracts.md)."""
from __future__ import annotations

from typing import Any

ERROR_TYPES = {2: "invalid_input", 4: "blocked", 5: "upstream_unavailable", 6: "schema_failure"}


def provenance(source_url: str, publisher: str, retrieved_at: str) -> dict[str, Any]:
    return {"source_url": source_url, "publisher": publisher, "retrieved_at": retrieved_at}


def error_envelope(code: int, message: str, meta: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"meta": meta, "results": [], "error": {"code": code, "type": ERROR_TYPES[code], "message": message}, **extra}
