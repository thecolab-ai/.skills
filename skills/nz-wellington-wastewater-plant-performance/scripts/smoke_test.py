#!/usr/bin/env python3
"""Offline parser tests against stored fixtures, then one bounded live check."""
import io
import json
import re
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def ask(*argv, pages, code=0):
    """Run the CLI with every request answered from `pages` (address to text or exception)."""
    def reply(url, **_):
        found = pages[url]
        if isinstance(found, Exception):
            raise found
        return found
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=reply), redirect_stdout(out), redirect_stderr(io.StringIO()):
        got = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert got == code, (argv, got, data.get("error"))
    assert data["meta"]["source_url"] and data["meta"]["publisher"] and data["meta"]["retrieved_at"].endswith("Z")
    assert "status" not in data
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_failures(pages, *argv):
    """Blocks, outages, a moved page and damaged replies are errors, never empty answers."""
    first = next(iter(pages))
    errors = cli.nzfetch
    limited = ask(*argv, pages={**pages, first: errors.RateLimited("HTTP 429", retry_after="50")}, code=4)
    assert limited["error"]["retry_after"] == "50"
    ask(*argv, pages={**pages, first: errors.Blocked("HTTP 403")}, code=4)
    ask(*argv, pages={**pages, first: errors.FetchError("timed out")}, code=5)
    ask(*argv, pages={**pages, first: errors.UnexpectedReply("HTTP 404")}, code=6)
    for damaged in ("", "<html><body>Something else</body></html>", "[]", "{}"):
        ask(*argv, pages={**pages, first: damaged}, code=6)


def check_fixtures():
    pages = {cli.link(plant): fixture(f"{slug}.html") for plant, slug in cli.PLANTS.items()}

    data = ask("report", pages=pages)
    rows = {row["plant"].split(" Wastewater")[0]: row for row in data["results"]}
    assert {name: row["published_rating"] for name, row in rows.items()} == {
        "Moa Point": "Non-compliant", "Porirua": "Compliant", "Seaview": "Non-compliant", "Western": "Compliant"}
    assert {row["reporting_month"] for row in rows.values()} == {"2026-09"} and data["meta"]["latest_data"] == "2026-09"
    assert "one unauthorised discharge" in " ".join(rows["Porirua"]["discharges"]), "a compliant rating does not hide a discharge"
    assert "Effluent is being pumped" in rows["Moa Point"]["commentary"][0], "joined letters are written out"
    assert list(rows["Seaview"]["other_sections"]) == ["Odour Treatment Project"]
    assert all(not row["not_stated"] for row in rows.values()) and not data["meta"]["partial"]
    print("[PASS] fixture ratings, months and discharge statements for four plants")

    assert ask("report", "--plant", "karori", pages=pages)["results"][0]["plant"].startswith("Western")
    assert ask("report", "--plant", "moa point WWTP", pages=pages)["meta"]["source_url"].endswith("moa-point-wastewater-treatment-plant")
    for bad in ("Upper Hutt", "Wellington", ""):
        ask("report", "--plant", bad, pages=pages, code=2)
    western = cli.link("Western")
    for broken in (pages[western].replace("Plant performance", "Something else"), pages[western].replace("September 2026", "soon"),
                   pages[western][:-20], cli.nzfetch.Blocked("HTTP 403")):
        part = ask("report", pages={**pages, western: broken})
        assert len(part["results"]) == 3 and part["meta"]["partial"] and "Western" in part["meta"]["skipped"][0]["record"]
    quiet = re.sub(r"There was one odour complaint in[^<]*", "", pages[western])
    assert quiet != pages[western]
    row, = ask("report", "--plant", "Western", pages={western: quiet})["results"]
    assert row["not_stated"] == ["odour_complaints"], "a blank section is named, not read as none"
    print("[PASS] fixture plant names, one broken page of four and a blank section")

    ask("report", "--plant", "Western", pages={western: pages[western].replace("September 2026", "September 2099")}, code=6)
    ask("report", "--plant", "Western", pages={western: pages[cli.link("Seaview")]}, code=6)
    check_failures({western: pages[western]}, "report", "--plant", "Western")
    print("[PASS] fixture wrong page, blocks, outages and changed formats")

def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


if __name__ == "__main__":
    check_fixtures()
    result = live("report")
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert "error" not in result, result["error"]
        assert len(result["results"]) == 4 and not result["meta"]["partial"], result["meta"]["skipped"]
        print("[PASS] live reports", {row["plant"].split(" Wastewater")[0]: row["reporting_month"] for row in result["results"]})
