#!/usr/bin/env python3
"""Check a trimmed response index and its live published count."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "responses.html"
TODAY = date(2026, 12, 23)


def check_fixture():
    rows = cli.parse(SAMPLE.read_text(encoding="utf-8"), TODAY)
    assert len(rows) == 3 and rows[0]["states"] == ["Queensland", "New South Wales"]
    assert rows[0]["listed_updated"] == "2026-11-26" and not rows[0]["over_90_days_old"]
    assert rows[1]["states"] == ["Western Australia"] and rows[1]["url"].endswith("red-dwarf-honey-bee")
    assert rows[2]["topics"] == ["Aquatic", "Animal"] and rows[2]["over_90_days_old"]


def main():
    check_fixture()
    print("[PASS] fixture: tags, dates and links")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except ValueError as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    assert len(data["results"]) == data["meta"]["total_listed"] > 0
    assert all(r["states"] and r["url"].startswith("https://www.outbreak.gov.au/") for r in data["results"])
    print(f"[PASS] live: {len(data['results'])} responses, latest listing date {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
