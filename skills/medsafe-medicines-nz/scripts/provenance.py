#!/usr/bin/env python3
"""Small stdlib output helpers; see the repository's docs/contracts.md."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

ERROR_TYPES = {
    2: "invalid_input",
    3: "missing_configuration",
    4: "blocked",
    5: "upstream_unavailable",
    6: "schema_failure",
    7: "unsupported_operation",
}


def provenance(
    source_url: str,
    publisher: str,
    *,
    licence: str | None = None,
    latest_data: str | None = None,
    retrieved_at: str | None = None,
) -> dict[str, Any]:
    """Use the original retrieval time for cached data; omit unknown source facts."""
    retrieved = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00")) if retrieved_at else datetime.now(timezone.utc)
    if retrieved.tzinfo is None or retrieved.utcoffset() is None:
        raise ValueError("retrieved_at must include a timezone")
    meta = {
        "source_url": source_url,
        "publisher": publisher,
        "retrieved_at": retrieved.astimezone(timezone.utc).isoformat(timespec="auto" if retrieved_at else "seconds").replace("+00:00", "Z"),
    }
    if licence:
        meta["licence"] = licence
    if latest_data:
        meta["latest_data"] = latest_data
    return meta


def result_envelope(results: list[Any], meta: dict[str, str]) -> dict[str, Any]:
    return {"meta": meta, "results": results}


def error_envelope(
    code: int,
    message: str,
    meta: dict[str, str],
    *,
    retry_after: str | None = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "type": ERROR_TYPES[code], "message": message}
    if retry_after is not None:
        error["retry_after"] = retry_after
    return {"meta": meta, "results": [], "error": error}
