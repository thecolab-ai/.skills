#!/usr/bin/env python3
"""Check forest notice fixtures and read one live notice list."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
INDEX = (ROOT / "source-sample.html").read_text()
DETAIL = (ROOT / "detail.html").read_text()
TODAY = date(2025, 12, 12)


def check_fixture():
    rows = cli.parse_index(INDEX, TODAY)
    assert rows["11"]["start"] == "2025-07-02" and rows["11"]["until"] == "further notice"
    assert rows["12"]["start"] == "2025-12-01" and rows["12"]["until"] == "2025-12-30"
    assert rows["12"]["date_context"] == "within listed dates"
    assert cli.detail(DETAIL, rows["11"], TODAY) == ["Example track.", "North & east", "South"]
    print("[PASS] fixture winter and summer dates, open end and details")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live index exit code {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live index exit code {code}: {data['error']['message']}")
        return 1
    assert data["results"]
    assert data["meta"]["total_listed"] == len(data["results"]) + data["meta"]["skipped_count"]
    if data["meta"]["partial"]:
        print("[WARN] skipped", data["meta"]["skipped"])
    assert all(r["start"] and r["until"] and r["url"].startswith(cli.BASE) for r in data["results"])
    print(f"[PASS] live {len(data['results'])} dated notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
