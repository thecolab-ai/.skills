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


def invoke(code, query="rose", sites=SITES, text=CSV, failure=None, final=None):
    out = io.StringIO()
    replies = iter(failure if isinstance(failure, list) else [sites, "\ufeff" + text])

    def response(url, **kwargs):
        if isinstance(failure, Exception):
            raise failure
        body = next(replies)
        if isinstance(body, Exception):
            raise body
        return body.encode(), "", url if url == cli.URL else final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), \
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
    invoke(6, text="Year,Annual Grade\n2026,New status\n")


def errors():
    for query in ("", "beach", "not a site"):
        invoke(2, query)
    for malformed in ("", "{}", SITES.replace('"features"', '"next":2,"features"'),
                      SITES.replace("Bondi", "Rose Bay"), SITES.replace("93c7", "bad!")):
        invoke(6, sites=malformed)
    for broken in ("", "Year,Annual\n", CSV[:-1], CSV.replace("Year", "Date"),
                   CSV.replace("2023", "2024")):
        invoke(6, text=broken)
    invoke(4, failure=[SITES, cli.nzfetch.Blocked("blocked")])
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


def check_duplicate_year():
    invoke(6, text="Year,Annual Grade\n2026,Unknown\n2026,Poor\n")
    invoke(6, text='Year,Annual Grade\n2026,"Broken\n2026,Poor\n')


def check_duplicate_site():
    sites = json.loads(SITES)
    rose = sites["features"][0]
    sites["features"].append({"properties": dict(rose["properties"], siteName=None)})
    invoke(6, sites=json.dumps(sites))


def partial_checks():
    sites = json.loads(SITES)
    rose, bondi = sites["features"]
    rose["geometry"] = {"type": "Point", "coordinates": [151.2, -33.8]}
    bondi["properties"]["id"] = None
    sites["features"].append(None)
    text = CSV.replace("2024,Poor", "2024,New status").replace("2022,Poor", "2022,Poor,other")
    data = invoke(0, "Rōse–Bay “Beach”", sites=json.dumps(sites), text=text)
    m = data["meta"]
    assert m["site_id"] == rose["properties"]["id"] and (m["latitude"], m["longitude"]) == (-33.8, 151.2)
    assert m["skipped_count"] == 4 and m["skipped"] == ["Bondi Beach", "site row 3", "year 2024", "year 2022"]
    assert m["partial"] and m["missing_years"] == [2022, 2024] and m["returned"] == 4
    assert "Skipped 4" in m["notice"] and "Bondi Beach" in m["notice"]
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--site", "Rose"]) == 0
    assert "Site latitude -33.8, longitude 151.2" in out.getvalue() and "Skipped 4" in out.getvalue()
    invoke(6, "Beach", sites=json.dumps(sites))
    invoke(6, "Bondi", sites=json.dumps(sites))
    invoke(6, "unknown", sites=json.dumps(sites))
    for broken in (CSV.replace("Good", ""), CSV.replace("2026", "2027"), CSV.replace("2025", "oops"),
                   CSV.replace("2025,Poor", '2025,"Poor')):
        m = invoke(0, text=broken)["meta"]
        assert m["skipped_count"] == 1 and m["returned"] == 5 and m["partial"]
    assert invoke(0, text=CSV.replace("2026,Poor", "2026,?"))["meta"]["latest_graded_year"] == "2025"


if __name__ == "__main__":
    check_duplicate_year()
    check_duplicate_site()
    partial_checks()
    invoke(6, text=CSV.splitlines(keepends=True)[0])
    invoke(6, final=cli.TREND.split("?")[0])
    invoke(6, final=cli.TREND + "405ce99c-7a0b-43f7-8d28-2ee0b65eebb5")
    invoke(0, final=cli.TREND.replace("?", "/?") + "93c7a40f-bf76-420d-9c53-2435adda70b9")
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixture()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
