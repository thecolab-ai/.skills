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
    page = fixture("warnings.html")
    pages = {cli.PAGE: page}

    data = ask("warnings", pages=pages)
    assert [(row["location"], row["issued_or_updated"]) for row in data["results"]] == [
        ("Lake Waihola", "2026-12-27"), ("Fraser River, near the Clyde-Alexandra river track.", "2026-11-20"),
        ("Lanes Dam, Alexandra", "2026-11-19"), ("Butchers Dam, Central Otago", "2026-11-06")]
    assert data["meta"]["latest_data"] == "2026-12-27" and data["meta"]["page_updated"] == "2026-12-27T14:52:47+13:00" and not data["meta"]["partial"]
    assert any("avoid contact with the water" in said for said in data["meta"]["council_statements"])
    print("[PASS] fixture warnings after a blank row, with dates and the council's advice")

    assert len(ask("warnings", "--place", "alexandra", pages=pages)["results"]) == 2
    missing = ask("warnings", "--place", "Hawea River", pages=pages)
    assert missing["results"] == [] and "not an all-clear" in missing["meta"]["notes"][0] and "known hotspot" in missing["meta"]["notes"][1]
    spots = ask("hotspots", pages=pages)["results"]
    assert len(spots) == 8 and spots[0] == {"location": "Silver Stream, Mosgiel", "kind": "Rivers"} and "Lethargy" not in str(spots)
    print("[PASS] fixture place search, no-match answer and separate hotspots")

    start, end = page.index("<table"), page.index("</table>") + 8
    clear = page[:start] + "<p>There are currently no toxic algae warnings in Otago.</p>" + page[end:]
    none = ask("warnings", pages={cli.PAGE: clear})
    assert none["results"] == [] and none["meta"]["warnings_posted"] == 0
    ask("warnings", pages={cli.PAGE: page[:start] + page[end:]}, code=6)
    ask("warnings", pages={cli.PAGE: re.sub(r"(?s)(river|Toxic algae location).*?</table>", r"\1</table>", page, count=1)}, code=6)
    print("[PASS] fixture no-warnings statement is accepted, a vanished table is not")

    loose = ask("warnings", pages={cli.PAGE: page.replace("27 December 2026", "late December")})
    assert loose["results"][0] == {"location": "Lake Waihola", "issued_or_updated": None, "date_as_published": "late December"} and loose["meta"]["notes"]
    blank = ask("warnings", pages={cli.PAGE: page.replace("Lanes Dam, Alexandra", "", 1)})
    assert blank["meta"]["partial"] and blank["meta"]["skipped_count"] == 1 and len(blank["results"]) == 3
    struck = ask("warnings", pages={cli.PAGE: page.replace("<p>Lake Waihola</p>", "<p><s>Lake Waihola</s></p>")})
    assert struck["meta"]["skipped"] == [{"record": "Lake Waihola", "reason": "crossed out"}]
    ask("warnings", "--place", "", pages=pages, code=2)
    ask("warnings", pages={cli.PAGE: page.replace("Date issued/updated", "Date lifted")}, code=6)
    ask("warnings", pages={cli.PAGE: page.replace("Lake Waihola</p>", "Lake Waihola</p>", 1)[:-30]}, code=6)
    check_failures(pages, "warnings")
    print("[PASS] fixture odd rows, blocks, outages and changed formats")

def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


if __name__ == "__main__":
    check_fixtures()
    result = live("warnings")
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert "error" not in result, result["error"]
        assert all(row["location"] for row in result["results"]) and result["meta"]["council_statements"]
        print("[PASS] live warnings", len(result["results"]), "latest", result["meta"]["latest_data"])
