#!/usr/bin/env python3
"""Check the saved pages, then the last 60 days live."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from unittest.mock import patch

import cli
from offline import ask, saved

PAGES = {cli.HOME: saved("home.html"), cli.ARCHIVE: saved("archive.html")}
PAGES.update({cli.YEAR.format(y): saved(f"{y}.html") for y in (1999, 2025, 2026)})


def fixture():
    with patch.object(cli, "today", lambda: date(2026, 12, 30)):
        data = ask(cli, PAGES, "changes")
    assert [(e["change_date"], e["topic"]) for e in data["results"]] == [
        ("2026-12-24", "Life Insurance"), ("2026-12-24", "Reciprocal agreements"), ("2026-12-24", "Idea Services")]
    first = data["results"][0]
    assert "they are treated as income" in first["lines"][0] and first["links"][0]["url"].endswith("/life-insurance-01.html")


def main():
    fixture()
    print("[PASS] fixture newest changes")
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main(["changes", "--days", "60", "--json"])
    data = json.loads(out.getvalue())
    reasons = [data["error"]["message"]] if "error" in data else [f["reason"] for f in data["meta"]["failed"]]
    if reasons:
        outage = all(r.startswith("network error") for r in reasons)
        print("[SKIP]" if outage else "[FAIL] live", "; ".join(reasons))
        return 0 if outage else 1
    assert not data["meta"]["unreadable_dates"] and data["meta"]["latest_data"] >= "2026-12-24"
    assert all(e["lines"] or e["topic"] for e in data["results"])
    print("[PASS] live changes", data["meta"]["matched"], "in 60 days, newest", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
