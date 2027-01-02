#!/usr/bin/env python3
"""Repository contract plus offline checks against trimmed real source files."""
import hashlib
import io
import json
import sys
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR.parents[1] / "lib"))

import cli  # noqa: E402
import core  # noqa: E402
import periods  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

FIXTURES = SKILL_DIR / "tests" / "fixtures"


def ask(argv, replies, text=False):
    """Run a command against saved replies: {url fragment: bytes or exception}. Returns (exit code, output)."""
    def fetch_bytes(url, **_kw):
        for fragment, reply in replies.items():
            if fragment in url:
                if isinstance(reply, Exception):
                    raise reply
                return reply, "application/octet-stream", url
        raise AssertionError(f"unexpected request: {url}")

    out, err = io.StringIO(), io.StringIO()
    with patch.object(core.nzfetch, "fetch_bytes", fetch_bytes), redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv if text else [*argv, "--json"])
    if text:
        return code, out.getvalue() + err.getvalue()
    assert not err.getvalue(), err.getvalue()
    payload = json.loads(out.getvalue())
    assert "status" not in payload and isinstance(payload["results"], list)
    assert payload["meta"]["source_url"].startswith("https://") and payload["meta"]["retrieved_at"].endswith("Z")
    assert ("error" in payload) == bool(code), payload
    return code, payload


def failure_checks(argv, url):
    """A blocked, unreachable or missing source is an error with its own exit code, never an empty answer."""
    limited = core.nzfetch.RateLimited("HTTP 429", retry_after="120")
    unreachable, missing = core.nzfetch.FetchError("timed out"), core.nzfetch.UnexpectedReply("HTTP 404")
    for reply, expected in ((limited, 4), (core.nzfetch.Blocked("challenge"), 4), (unreachable, 5), (missing, 6)):
        code, payload = ask(argv, {url: reply})
        assert code == expected == payload["error"]["code"] and payload["results"] == [], payload
    assert ask(argv, {url: limited})[1]["error"]["retry_after"] == "120"
    code, output = ask(argv, {url: limited}, text=True)
    assert code == 4 and "retry after: 120" in output and "Traceback" not in output, output
    print("[PASS] blocked, unreachable and missing sources are errors, not empty answers")


PAGE_URL, FILE_URL = "further-information", ".xlsx"
# Five regions and three councils, March to November 2026, from the November 2026 workbook captured 2026-12-30.
BOOK = (FIXTURES / "housing-dashboard-november-2026-excerpt.xlsx").read_bytes()


def page(body):
    link = f"/assets/Uploads/Housing-dashboard-data-download-November-2026.xlsx?m={hashlib.sha1(body).hexdigest()}"
    return f'<html><a href="{link}">Housing dashboard data download</a></html>'.encode()


def source(body=BOOK):
    return {PAGE_URL: page(body), FILE_URL: body}


def edited(change, part="xl/sharedStrings.xml"):
    """The excerpt with one part changed, to imitate a changed or odd source."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(BOOK)) as old, zipfile.ZipFile(out, "w") as new:
        for name in old.namelist():
            body = old.read(name).decode()
            if name == part:
                assert change(body) != body
                body = change(body)
            new.writestr(name, body)
    return source(out.getvalue())


def main() -> int:
    periods.today = lambda: date(2026, 12, 30)
    code, data = ask(["places", "--area", "Hamilton"], source())
    assert code == 0 and data["results"] == [{"area": "Hamilton City", "area_type": "council", "month": "2026-11", "contracted_places": 546}], data
    assert data["meta"]["latest_data"] == "2026-11" and not data["meta"]["partial"], data["meta"]
    assert ask(["places", "--area", "NZ"], source())[1]["results"][0]["contracted_places"] == 5864
    code, data = ask(["places", "--area", "Wellington"], source())
    assert [(r["area"], r["area_type"], r["contracted_places"]) for r in data["results"]] == [("Wellington", "region", 627), ("Wellington City", "council", 260)], data
    assert "matches 2 areas" in data["meta"]["warnings"][0]
    row = ask(["places", "--area", "Waikato District"], source())[1]["results"][0]
    assert row["contracted_places"] is None and "suppressed" in row["note"], row
    assert "not published - suppressed" in ask(["places", "--area", "Waikato District"], source(), text=True)[1]
    rows = ask(["places", "--area", "Waikato Region", "--from", "2026-06"], source())[1]["results"]
    assert [r["contracted_places"] for r in rows] == [587, 587, 609, 622, 620, 626] and {r["area"] for r in rows} == {"Waikato"}, rows
    print("[PASS] fixture places, a name shared by a region and a council, and hidden figures as null")

    code, data = ask(["households", "--area", "Waikato"], source())
    assert [(r["programme"], r.get("households_housed"), r.get("households_waiting"), r.get("households_in_service")) for r in data["results"]] == [
        ("Housing First", 164, 59, None), ("Rapid Rehousing", 58, 84, None), ("Sustaining Tenancies", None, None, 270)], data
    rows = ask(["households", "--area", "Auckland", "--programme", "housing-first", "--from", "2026-07", "--to", "2026-11"], source())[1]["results"]
    assert [r["provisional"] for r in rows] == [False, False, True, True, True] and rows[-1]["households_housed"] == 1736, rows
    code, data = ask(["households", "--area", "Taranaki", "--programme", "rapid-rehousing"], source())
    assert data["results"][0]["households_waiting"] == 0 and any("published 0" in w for w in data["meta"]["warnings"]), data
    print("[PASS] fixture households, provisional months and published zeros")

    for argv, said in (
        (["places", "--area", "Atlantis"], "no area"), (["households", "--area", "Hamilton"], "Choose from"), (["places", "--from", "2026-01"], "need --area"),
        (["places", "--area", "Waikato", "--from", "2026-13"], "YYYY-MM"), (["places", "--area", "Waikato", "--from", "2027-01"], "2026-11"),
        (["places", "--area", ""], "empty value"), (["households", "--programme", "x"], "invalid choice"),
    ):
        code, data = ask(argv, source())
        assert code == 2 and said in data["error"]["message"], (argv, data)
    code, data = ask(["places", "--area", "Waikato Region", "--from", "2026-01", "--to", "2027-02"], source())
    assert code == 0 and any("newest month is 2026-11" in w for w in data["meta"]["warnings"]), data["meta"]
    print("[PASS] unknown areas, programmes and months are refused")

    code, data = ask(["places"], edited(lambda body: body.replace(">2608<", ">about 2600<")))
    assert code == 0 and data["meta"]["partial"] and "about 2600" in data["meta"]["skipped"][0], data["meta"]
    assert any(w.startswith("INCOMPLETE") and "Auckland" in w for w in data["meta"]["warnings"]), data
    for change in (("Contracted Places", "Places"), ("reporting_month", "month"), ("area_type", "type")):
        assert ask(["places"], edited(lambda body, change=change: body.replace(*change)))[0] == 6, change
    assert ask(["households"], edited(lambda body: body.replace("Supported housing", "Other"), "xl/workbook.xml"))[0] == 6
    assert ask(["places"], {PAGE_URL: b"<html>no link</html>"})[0] == 6
    assert ask(["places"], {PAGE_URL: page(BOOK), FILE_URL: BOOK[:5000]})[0] == 5
    print("[PASS] one odd cell is skipped and named; a changed workbook or cut-off download is an error")

    periods.today = lambda: date(2027, 6, 1)
    assert ask(["places"], source())[1]["meta"]["warnings"][0].startswith("STALE")
    failure_checks(["places"], PAGE_URL)
    return run_contract_test(SKILL_DIR)


if __name__ == "__main__":
    raise SystemExit(main())
