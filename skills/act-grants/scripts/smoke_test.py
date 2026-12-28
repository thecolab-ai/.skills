#!/usr/bin/env python3
"""Verify trimmed ACT directory cards and current directory coverage."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/grants.html").read_text(encoding="utf-8")


def invoke(*args, page=PAGE, code=0, today=date(2026, 12, 23)):
    with patch.object(cli, "fetch_text", side_effect=[page]):
        data = cli.lookup(list(args) + ["--json"], today)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def fixtures():
    data = invoke("--listed", "open")
    m = data["meta"]
    assert m["returned"] == 2 and m["total"] == 4 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] == "2026-09-10" and "12 February" in m["note"] and "unverified" in m["note"]
    disability, health = data["results"]
    assert disability["audience"] == ["Business", "Not-for-profit or community group"]
    assert disability["benefit"] == "Up to $15,000" and "small businesses" in disability["who_can_apply"]
    assert health["status_label"] == "Open until 12:00 am 17 February 2027"
    ongoing, = invoke("--listed", "ongoing")["results"]
    assert ongoing["benefit"] is None and ongoing["categories"] == ["Health"]
    youth, = invoke("--search", "YOUTH")["results"]
    assert youth["status_label"] == "Closed, applications open 1 February 2027"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: missing benefits, applicant tags and status qualifiers")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP] live", data["error"])
    else:
        assert data["results"], data
        m = data["meta"]
        print("[PASS] live", m["returned"], "of", m["total"], "directory entries. Skipped", m["skipped"])
