#!/usr/bin/env python3
"""Offline parser tests against stored fixtures, then one bounded live check."""
import io
import json
import re
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


CLOCK = None  # set to an ISO time to test at that moment


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat(CLOCK).astimezone(tz)


def clock():
    return patch.object(cli, "datetime", Fixed) if CLOCK else nullcontext()


def ask(*argv, pages, code=0):
    """Run the CLI with every request answered from `pages` (address to text or exception)."""
    def reply(url, **_):
        found = pages[url]
        if isinstance(found, Exception):
            raise found
        return found
    out = io.StringIO()
    with clock(), patch.object(cli.nzfetch, "fetch_text", side_effect=reply), redirect_stdout(out), redirect_stderr(io.StringIO()):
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
    global CLOCK
    CLOCK = "2026-12-30T19:17:00+12:00"
    levels, rain = cli.PAGES["levels"], cli.PAGES["rain"]
    pages = {levels: fixture("levels.html"), rain: fixture("rain.html")}

    data = ask("levels", pages=pages)
    rows = {row["site"]: row for row in data["results"]}
    assert len(rows) == 7 and data["meta"]["latest_data"] == "2026-12-30T18:40:00+12:00" and not data["meta"]["partial"]
    top = rows["Amisfield Burn at Top Take"]
    assert (top["catchment"], top["site_id"], top["water_level_m"], top["flow_m3_per_s"], top["age_minutes"]) == ("Upper Clutha", "EY217", 1.4, 0.143, 72)
    assert rows["Dart at The Hillocks"]["water_level_m"] is None and rows["Dart at The Hillocks"]["flow_m3_per_s"] == 83.23, "a dash is not zero"
    assert rows["Lowburn at Sugarloaf Drive"]["published_status"] is None
    assert rows["Pomahaka at Glenken"]["catchment"] == "South Otago"
    assert any("Cardrona at Callaghans Creek" in note for note in data["meta"]["notes"]), "a reading over 3 hours old is pointed out"
    print("[PASS] fixture levels, flows, missing values and reading times")

    lake = ask("levels", "--site", "Lake Wānaka", pages=pages)
    assert lake["results"] == [] and lake["meta"]["partner_sites_not_returned"][0]["owner"] == "Earth Sciences New Zealand" and lake["meta"]["notes"]
    wet, = ask("rain", "--site", "Moa Flat", pages=pages)["results"]
    assert (wet["rain_1h_mm"], wet["rain_2h_mm"], wet["rain_7d_mm"]) == (0.0, 0.5, 13.0)
    assert {row["catchment"] for row in ask("rain", "--catchment", "upper clutha", pages=pages)["results"]} == {"Upper Clutha"}
    assert ask("levels", "--limit", "2", pages=pages)["meta"]["truncated"]
    for bad in (("levels", "--site", "Waikato River"), ("rain", "--catchment", "Southland"), ("rain", "--site", "")):
        ask(*bad, pages=pages, code=2)
    print("[PASS] fixture rainfall, partner stations, limit and refused filters")

    page = pages[levels]
    odd = ask("levels", pages={levels: page.replace(" 1.4 ", " high ").replace("2026-12-30 18:00:00", "2027-02-30 18:00:00", 1)})
    assert odd["meta"]["partial"] and odd["meta"]["skipped_count"] == 2 and len(odd["results"]) == 5
    short = ask("levels", pages={levels: page.replace('grouplength="2"', 'grouplength="9"', 1)})
    assert short["meta"]["partial"] and "9 sites but 2" in short["meta"]["skipped"][0]["reason"]
    CLOCK = "2026-12-31T19:17:00+12:00"
    assert "out of date" in ask("levels", pages=pages)["meta"]["notes"][0]
    CLOCK = "2026-12-29T19:17:00+12:00"
    ask("levels", pages=pages, code=6)
    CLOCK = "2026-12-30T19:17:00+12:00"
    ask("levels", pages={levels: page[:-60]}, code=6)
    ask("levels", pages={levels: page.replace("Flow (m^3/s)", "Flow (L/s)")}, code=6)
    check_failures({levels: page}, "levels")
    check_failures({rain: pages[rain]}, "rain")
    CLOCK = None
    print("[PASS] fixture odd rows, stale tables, blocks, outages and changed formats")

def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


if __name__ == "__main__":
    check_fixtures()
    for kind, fewest in (("levels", 50), ("rain", 20)):
        result = live(kind)
        if result.get("error", {}).get("code") in (4, 5):
            print("[SKIP] live", kind, result["error"]["message"])
        else:
            assert "error" not in result, result["error"]
            assert len(result["results"]) > fewest, "far fewer sites than usual"
            print("[PASS] live", kind, len(result["results"]), "sites, latest", result["meta"]["latest_data"])
