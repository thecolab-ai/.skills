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
    """Run the CLI with every request answered from `pages` (address to text, exception or function of the request)."""
    def reply(url, **sent):
        found = pages[url]
        if isinstance(found, Exception):
            raise found
        return found(sent) if callable(found) else found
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


CLOCK = "2026-12-30T20:36:00+13:00"


def check_fixtures():
    listed = fixture("all.json")
    pages = {cli.ALL: listed, cli.BASE + "images/ruapehunorth.json": fixture("ruapehunorth.json")}

    every = ask("latest", pages=pages)
    assert len(every["results"]) == 11 and len({row["camera_id"] for row in every["results"]}) == 11 and not every["meta"]["partial"]
    views = ask("latest", "Mt Ruapehu", pages=pages)["results"]
    assert [row["camera_id"] for row in views] == ["ruapehunorth", "ruapehueast", "ruapehusouth"]
    assert views[0]["taken_at"] == "2026-12-30T20:30:00+13:00" and views[0]["minutes_old"] == 6
    assert views[0]["image_url"] == cli.BASE + "latest/ruapehunorth.jpg" and (views[0]["latitude"], views[0]["longitude"]) == (-39.16732, 175.48055)
    for name, count in (("White Island", 2), ("Whakaari", 2), ("whakatane", 1), ("Tongariro", 3), ("te maari", 1), ("Mount Taranaki", 1), ("raoul island", 1), ("Ngāuruhoe", 2)):
        assert len(ask("latest", name, pages=pages)["results"]) == count, name
    print("[PASS] fixture eleven cameras once each, found by volcano, title and id")

    past = ask("history", "ruapehunorth", "--limit", "3", pages=pages)
    assert [row["taken_at"][11:16] for row in past["results"]] == ["20:30", "20:20", "20:10"] and past["meta"]["truncated"] and past["meta"]["matched"] == 15
    assert past["results"][0]["image_url"] == cli.BASE + "images/DISC.0120261230203000NZDT.jpg"
    winter = cli.taken(" 12:05 am (NZST) 1 Jul 2026")
    assert winter.isoformat() == "2026-07-01T00:05:00+12:00"
    print("[PASS] fixture picture history, midnight and winter time")

    ask("latest", "Vesuvius", pages=pages, code=2)
    ask("history", "Ruapehu", pages=pages, code=2)
    stale = ask("latest", "Taranaki", pages={cli.ALL: listed.replace("8:30 pm (NZDT) 30 Dec", "8:30 pm (NZDT) 28 Dec")})
    assert "more than an hour old" in stale["meta"]["notes"][0] and stale["results"][0]["minutes_old"] == 2886
    groups = json.loads(listed)
    groups[2]["features"][0]["properties"]["latest-timestamp"] = "offline"
    del groups[1]["features"][0]["properties"]["latest-image-large"]
    odd = ask("latest", pages={cli.ALL: json.dumps(groups)})
    assert [one["record"] for one in odd["meta"]["skipped"]] == ["raoulisland", "ruapehunorth"] and len(odd["results"]) == 9
    groups = json.loads(listed)
    for group in groups:
        for item in group["features"]:
            if item["id"] in ("taranaki", "tongariro"):
                item["properties"]["latest-timestamp"] = None
    broken = {**pages, cli.ALL: json.dumps(groups)}
    assert "could not be read" in ask("latest", "Taranaki", pages=broken, code=6)["error"]["message"]
    ask("history", "tongariro", pages=broken, code=6)
    ask("latest", "Vesuvius", pages=broken, code=2)
    assert len(ask("latest", "Tongariro", pages=broken)["results"]) == 2
    stamps = ["1:50 am (NZDT)", "2:10 am (NZDT)", "2:50 am (NZDT)", "2:00 am (NZST)", "2:10 am (NZST)", "3:00 am (NZST)"]
    autumn = {"id": "ruapehunorth", "images": [[f"images/{at}.jpg", f"images/t{at}.jpg", f" {stamp} 4 Apr 2027"] for at, stamp in enumerate(stamps)]}
    back = ask("history", "ruapehunorth", pages={**pages, cli.BASE + "images/ruapehunorth.json": json.dumps(autumn)})["results"]
    assert [row["image_url"][-5] for row in back] == ["5", "4", "3", "2", "1", "0"]
    assert "02:10 NZST" in cli.line(back[1]) and "02:10 NZDT" in cli.line(back[4])
    empty = json.loads(pages[cli.BASE + "images/ruapehunorth.json"])
    none = ask("history", "ruapehunorth", pages={**pages, cli.BASE + "images/ruapehunorth.json": json.dumps({**empty, "images": []})})
    assert none["results"] == [] and "no recent pictures" in none["meta"]["notes"][0]
    ask("history", "ruapehunorth", pages={**pages, cli.BASE + "images/ruapehunorth.json": json.dumps({**empty, "id": "other"})}, code=6)
    check_failures(pages, "latest")
    print("[PASS] fixture stale, odd and missing pictures, blocks and outages")

def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


if __name__ == "__main__":
    check_fixtures()
    CLOCK = None
    result = live("history", "ruapehunorth", "--limit", "3")
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert "error" not in result, result["error"]
        assert len(result["results"]) == 3 and all(row["image_url"].endswith(".jpg") for row in result["results"])
        print("[PASS] live Ruapehu pictures, newest", result["meta"]["latest_data"])
