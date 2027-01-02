#!/usr/bin/env python3
"""Repository contract plus offline checks against trimmed real source files."""
import hashlib
import io
import json
import re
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

# A few areas and periods from the October 2026 and June 2026 workbooks, captured 2026-12-30.
LOCAL = (FIXTURES / "lhs-october-2026-excerpt.xlsx").read_bytes()
CHANGE = (FIXTURES / "chai-june-2026-excerpt.xlsx").read_bytes()


def source(local=LOCAL, change=CHANGE):
    def page(name, body):
        return f'<html><a href="/assets/{name}?m={hashlib.sha1(body).hexdigest()}">data download</a></html>'.encode()
    return {"/assets/LHS": local, "/assets/CHAI": change, "about-the-local": page("LHS-data-download-October-2026.xlsx", local),
            "about-the-indicators": page("CHAI-data-download-June-2026-v2.xlsx", change)}


def edited(body, old, new, part="xl/sharedStrings.xml"):
    """A workbook with one part changed, to imitate a changed or odd source."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(body)) as before, zipfile.ZipFile(out, "w") as after:
        for name in before.namelist():
            text = before.read(name).decode()
            if name == part:
                assert old in text, old
                text = text.replace(old, new)
            after.writestr(name, text)
    return out.getvalue()


def main() -> int:
    periods.today = lambda: date(2026, 12, 30)
    code, data = ask(["ratio"], source())
    assert code == 0 and data["results"] == [{"area": "New Zealand", "area_type": "national", "quarter_ending": "2026-06", "price_to_income_ratio": 7.8939}], data
    assert "after tax" in data["meta"]["figures"] and data["meta"]["latest_data"] == "2026-06", data["meta"]
    code, data = ask(["ratio", "--area", "Queenstown", "--area", "Lower Hutt"], source())
    assert [(r["area"], r["price_to_income_ratio"]) for r in data["results"]] == [("Lower Hutt City", 6.1933), ("Queenstown Lakes District", 11.0535)], data
    assert any("the only name that starts with it" in w for w in data["meta"]["warnings"]), data["meta"]
    rows = ask(["ratio", "--area", "NZ", "--from", "2025-06", "--to", "2026-03"], source())[1]["results"]
    assert [r["quarter_ending"] for r in rows] == ["2025-06", "2025-09", "2025-12", "2026-03"], rows
    assert len(ask(["ratio", "--all"], source())[1]["results"]) == 4
    print("[PASS] fixture ratios, one per area and quarter")

    # The source writes 0 where it has no ratio, as for Wairoa in June 2026. A home never costs 0 times income.
    gap = source(edited(LOCAL, "<v>6.1933</v>", "<v>0</v>", "xl/worksheets/sheet1.xml"))
    code, data = ask(["ratio", "--area", "Lower Hutt"], gap)
    assert code == 0 and data["results"][0]["quarter_ending"] == "2026-03" and data["results"][0]["price_to_income_ratio"] > 1, data
    assert "The newest Lower Hutt City figure is for 2026-03, not 2026-06." in data["meta"]["warnings"], data["meta"]
    code, data = ask(["ratio", "--area", "Lower Hutt", "--from", "2026-06"], gap)
    assert data["results"][0]["price_to_income_ratio"] is None and any("Lower Hutt City 2026-06" in w for w in data["meta"]["warnings"]), data
    code, data = ask(["ratio", "--from", "2026-04", "--to", "2026-05"], source())
    assert code == 0 and data["results"] == [] and any("no quarter ends in it" in w for w in data["meta"]["warnings"]), data
    code, data = ask(["rent-share", "--area", "Auckland", "--from", "2014-01", "--to", "2017-12"], source())
    assert data["results"] == [] and any("2013, 2018" in w for w in data["meta"]["warnings"]), data
    print("[PASS] a ratio of 0 is no figure; an empty period says why")

    code, data = ask(["change", "--area", "Auckland", "--area-type", "council"], source())
    assert [(r["indicator"], r["annual_change_percent"]) for r in data["results"]] == [
        ("Rent affordability index", 3.41), ("Deposit affordability index", 5.94), ("Mortgage affordability index", 4.07)], data
    assert "became more affordable" in data["meta"]["figures"] and any("cannot show which area" in w for w in data["meta"]["warnings"]), data["meta"]
    code, data = ask(["change", "--area", "Wellington", "--indicator", "rent"], source())
    assert {r["area_type"] for r in data["results"]} == {"region", "council"} and "matches 2 areas" in data["meta"]["warnings"][1], data
    assert ask(["change", "--area", "Lower Hutt", "--indicator", "rent"], source())[1]["results"][0]["area"] == "Hutt City"
    # The source writes 0 for the first year's change, which would read as "no change".
    rows = ask(["change", "--area", "NZ", "--indicator", "rent", "--from", "2007-12", "--to", "2008-12"], source())[1]["results"]
    assert [r["annual_change_percent"] is None for r in rows] == [True, True, True, True, False], rows
    class Lone:  # the national house price index holds 1.5269 for March 1970, then starts at 0.0584 in September 1979
        url = "https://www.hud.govt.nz/"

        def table(self, _sheet, _columns):
            for number, (day, index, change) in enumerate((("25658", "1.5269", "0"), ("29128", "0.0584", "0"), ("29494", "0.0906", "0.55137"))):
                yield {"_row": str(number), "quarter": day, "area_type": "NZ", "area_name": "New Zealand", "index_name": "House price index",
                       "index_value": index, "annual_change": change}
    strays = []
    table = cli.read_change(Lone(), ["house-price"], [], strays)["house-price"]
    assert sorted(key[2] for key in table) == ["1979-09", "1980-09"] and "1.5269 stands alone" in strays[0][1], (table, strays)
    print("[PASS] fixture changes in percent; a change with no earlier year is null, not 0")

    code, data = ask(["rent-share", "--area", "Queenstown Lakes"], source())
    assert data["results"][0]["percent_spending_40_or_more"] == 21.5 and data["results"][0]["census_year"] == 2023, data
    row = ask(["rent-share", "--area", "Chatham Islands"], source())[1]["results"][0]
    assert row["percent_spending_50_or_more"] is None and "not published" in row["note"], row
    assert len(ask(["rent-share", "--area", "Auckland", "--from", "2001-01"], source())[1]["results"]) == 5
    print("[PASS] fixture census rent shares, with gaps as null")

    for argv, said in (
        (["ratio", "--area", "Atlantis"], "no area"), (["ratio", "--area", "Wellington"], "no area"), (["rent-share"], "councils only"),
        (["ratio", "--all", "--area", "NZ"], "leave out"), (["ratio", "--from", "2030-01"], "2026-06"), (["ratio", "--from", "June"], "YYYY-MM"),
        (["change", "--indicator", "food"], "invalid choice"), (["ratio", "--area", ""], "empty value"), (["ratio", "--area-type", "region"], "no region"),
    ):
        code, data = ask(argv, source())
        assert code == 2 and said in data["error"]["message"], (argv, data)
    print("[PASS] unknown areas, indicators and periods are refused")

    sheet = "xl/worksheets/sheet1.xml"
    code, data = ask(["ratio", "--all"], source(edited(LOCAL, "<v>6.1933</v>", "<v>-1</v>", sheet)))
    assert code == 0 and data["meta"]["partial"] and "Lower Hutt City" in data["meta"]["skipped"][0], data["meta"]
    code, data = ask(["ratio", "--area", "NZ", "--from", "2025-06"], source(edited(LOCAL, "<v>7.8939</v>", "<v>-7</v>", sheet)))
    assert code == 0 and any(w.startswith("INCOMPLETE") and "2026-06" in w for w in data["meta"]["warnings"]), data["meta"]
    # A change column switched from fractions to percent must stop the answer.
    percents = re.sub(r'(<c r="G\d+" t="n"><v>)(-?[\d.]+)', lambda m: f"{m[1]}{float(m[2]) * 100}", zipfile.ZipFile(io.BytesIO(CHANGE)).read(sheet).decode())
    whole = zipfile.ZipFile(io.BytesIO(CHANGE)).read(sheet).decode()
    assert ask(["change", "--area", "NZ"], source(change=edited(CHANGE, whole, percents, sheet)))[0] == 6
    code, data = ask(["change", "--area", "NZ"], source(change=edited(CHANGE, "<v>0.034979</v>", "<v>3.4979</v>", sheet)))
    assert code == 0 and data["results"][0]["annual_change_percent"] is None and data["meta"]["partial"], data
    for old in ("area_name", "Timeseries Median-Median ratio"):
        assert ask(["ratio"], source(edited(LOCAL, old, "other")))[0] == 6, old
    assert ask(["ratio"], {**source(), "/assets/LHS": LOCAL[:3000]})[0] == 5
    assert ask(["ratio"], {"about-the-local": b"<html></html>"})[0] == 6
    print("[PASS] one odd cell is skipped and named; changed units, columns or files are errors")

    assert ask(["ratio"], source())[1]["meta"]["warnings"][0].startswith("STALE")
    periods.today = lambda: date(2026, 9, 30)
    assert not any(w.startswith("STALE") for w in ask(["ratio"], source())[1]["meta"]["warnings"])
    failure_checks(["ratio"], "about-the-local")
    return run_contract_test(SKILL_DIR)


if __name__ == "__main__":
    raise SystemExit(main())
