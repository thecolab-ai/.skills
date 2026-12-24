#!/usr/bin/env python3
"""Test Beachwatch site lookup and annual exports."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SITES = (ROOT / "tests/fixtures/sites.json").read_text()
CSV = (ROOT / "tests/fixtures/rose.csv").read_text()


def invoke(code, query="rose", sites=SITES, text=CSV, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=failure or [sites, "\ufeff" + text]), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        assert cli.main(["--json", "--site", query]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0, "Rose Bay Beach")
    m = data["meta"]
    assert m["returned"] == 6 and m["sites_checked"] == 2 and m["paging_complete"]
    assert m["grades_url"] == cli.TREND + "93c7a40f-bf76-420d-9c53-2435adda70b9"
    assert m["latest_data"] == "2026" and not m["stale"] and m["missing_years"] == []
    assert data["results"][0]["annual_grade"] == "Poor" and data["results"][-1]["annual_grade"] == "Good"
    old = invoke(0, text="Year,Annual Grade\n2024,Poor\n2022,Fair\n")
    assert old["meta"]["stale"] and old["meta"]["missing_years"] == [2023]

    blue = invoke(0, text=(ROOT / "tests/fixtures/blue.csv").read_text())
    assert blue["meta"]["latest_graded_year"] == "2026" and not blue["meta"]["stale"]
    assert blue["results"][2] == dict(year="2024", annual_grade=None, source_label="Not available")
    assert blue["results"][3]["annual_grade"] == "Very Good"
    chifley = (ROOT / "tests/fixtures/chifley.csv").read_text()
    ungraded = invoke(0, text=chifley)
    assert ungraded["meta"]["latest_data"] == "2026" and ungraded["meta"]["latest_graded_year"] is None
    assert ungraded["meta"]["partial"] and all(r["annual_grade"] is None for r in ungraded["results"])
    assert ungraded["results"][0]["source_label"] == "Follow up"
    mixed = invoke(0, text=chifley + "2023,Good\n")
    assert mixed["meta"]["latest_graded_year"] == "2023" and mixed["meta"]["stale"]
    invoke(6, text=chifley.replace("Follow up", "New status"))


def errors():
    for query in ("", "beach", "not a site"):
        invoke(2, query)
    for malformed in ("", "{}", SITES.replace('"features"', '"next":2,"features"'),
                      SITES.replace("Bondi", "Rose Bay"), SITES.replace("93c7", "bad!")):
        invoke(6, sites=malformed)
    for broken in ("", "Year,Annual Grade\n", CSV[:-1], CSV.replace("Year", "Date"),
                   CSV.replace("2023", "2024"), CSV.replace("Good", ""), CSV.replace("2026", "2027")):
        invoke(6, text=broken)
    invoke(4, failure=[SITES, cli.nzfetch.Blocked("blocked")])
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixture()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
