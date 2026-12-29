#!/usr/bin/env python3
"""Check an example fare period and the published fare page."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = (f'<meta name="dcterms.modified" content="{SAMPLE["modified"]}" />'
        f'<h1>Bus tickets and fares</h1><h2>{SAMPLE["heading"]}</h2>'
        '<p>Example from Monday 25 January 2027. Example free up until last services on 24 January 2027.</p>'
        + "".join(f"<h2>{title}</h2>{body}" for title, body in SAMPLE["sections"])
        + "<!-- coveooff: index --></html>")


def fixture():
    doc = cli.parse(PAGE, cli.datetime(2026, 12, 24).date())
    m = doc["meta"]
    assert m["returned"] == 4 and m["total"] == 4 and not m["partial"]
    assert m["announced_start"] == "2027-01-25" and m["free_through_last_service"] == "2027-01-24"
    assert m["period_hours"] == 3 and m["fare_aud"] == "1"
    assert [r["category"] for r in doc["results"]] == ["free", "free", "paying", "payment"]


def main():
    fixture()
    print("[PASS] fixture: fare, dates and groups")
    doc = cli.lookup([])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert m["returned"] == len(doc["results"]) > 0 and m["period_hours"] and m["announced_start"]
    print("[PASS] entries", m["returned"], "partial", m["partial"], "modified", m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
