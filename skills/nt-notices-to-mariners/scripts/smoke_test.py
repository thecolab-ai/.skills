#!/usr/bin/env python3
"""Check both notice table layouts and one live index."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/notices.html").read_text()


def fixture():
    (local, coastal), skipped = cli.parse(PAGE, date(2026, 12, 23))
    assert not skipped
    assert local["section"] == "local" and local["title"].endswith("Example & Sample")
    assert coastal["notice_type"] == "Permanent" and coastal["published"] == "2025-01-02"
    assert "2024" in coastal["title"] and coastal["pdf_url"].endswith("/example-bay.pdf")
    print("[PASS] fixture both table layouts and publication dates")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert len(data["results"]) == data["meta"]["total_notices"] == sum(data["meta"]["section_counts"].values())
    assert all(data["meta"]["section_counts"].values()) and all(r["pdf_url"] for r in data["results"])
    print(f"[PASS] live NT notice rows {data['meta']['section_counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
