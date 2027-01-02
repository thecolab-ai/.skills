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

# Seven areas from the workbook published 22 May 2026, captured 2026-12-30.
BOOK = (FIXTURES / "uld-may-2026-excerpt.xlsx").read_bytes()
SHEET = "xl/worksheets/sheet2.xml"


def source(body=BOOK):
    link = f"/assets/Urban-land-dashboard-data-download-December-2025.xlsx?m={hashlib.sha1(body).hexdigest()}"
    return {"/assets/": body, "/data-download": f'<html><a href="{link}">Data download</a></html>'.encode()}


def edited(old, new, part=SHEET):
    """The workbook with one part changed, to imitate a changed or odd source."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(BOOK)) as before, zipfile.ZipFile(out, "w") as after:
        for name in before.namelist():
            text = before.read(name).decode()
            if name == part:
                assert old in text, old
                text = text.replace(old, new)
            after.writestr(name, text)
    return out.getvalue()


def main() -> int:
    periods.today = cli.today = lambda: date(2026, 12, 30)
    code, data = ask(["new-builds", "--area", "Queenstown", "--type", "houses"], source())
    row = data["results"][0]
    assert code == 0 and (row["sale_price_per_m2"], row["construction_cost_per_m2"], row["price_cost_ratio"], row["date"]) == (9306.34, 5870.39, 1.59, "2025-06-30"), data
    assert data["meta"]["published"] == "2026-05-22" and "NZ dollars per square metre" in data["meta"]["figures"], data["meta"]
    data = ask(["new-builds"], source())[1]
    assert {r["area"] for r in data["results"]} == {"New Zealand"} and [r["dwelling_type"] for r in data["results"]] == list(cli.TYPES.values()), data
    assert ask(["new-builds", "--area", "Lower Hutt", "--type", "total"], source())[1]["results"][0]["area"] == "Hutt City"
    # The source has a price, a blank cost and a ratio of 0 for this one.
    row = ask(["new-builds", "--area", "Nelson", "--type", "apartments"], source())[1]["results"][0]
    assert row["sale_price_per_m2"] == 9967.71 and row["price_cost_ratio"] is None and row["construction_cost_per_m2"] is None and "not published" in row["note"], row
    print("[PASS] fixture new-build prices and costs; a ratio of 0 behind a blank cost is null")

    data = ask(["new-builds", "--area", "Opotiki", "--type", "units"], source())[1]
    assert data["results"][0]["date"] == "2008-06-30" and "newest Ōpōtiki District figure" in data["meta"]["warnings"][0], data
    data = ask(["new-builds", "--area", "NZ", "--type", "houses", "--from", "2023", "--to", "2027"], source())[1]
    assert [r["date"][:4] for r in data["results"]] == ["2023", "2024", "2025"] and any("nothing later" in w for w in data["meta"]["warnings"]), data
    data = ask(["new-builds", "--all"], source())[1]
    assert len({(r["area"], r["dwelling_type"]) for r in data["results"]}) == len(data["results"]) and any("are older than" in w for w in data["meta"]["warnings"]), data["meta"]
    print("[PASS] older and missing years are named")

    rows = ask(["rural-urban", "--area", "Queenstown Lakes", "--from", "2014"], source())[1]["results"]
    assert [(r["valuation_date"], r["rural_urban_ratio"], bool(r["quality_flag"])) for r in rows] == [
        ("2014-09-30", 1.619, False), ("2017-09-30", 1.785, False), ("2021-09-30", 2.541, True), ("2024-09-30", 3.439, False)], rows
    row = ask(["rural-urban", "--area", "Dunedin", "--from", "2016", "--to", "2016"], source())[1]["results"][0]
    assert row["rural_urban_ratio"] == 0.946 and row["rural_urban_difference_per_m2"] == -6.961, row
    assert "-$6.96/m2" in ask(["rural-urban", "--area", "Dunedin", "--from", "2016"], source(), text=True)[1]
    data = ask(["rural-urban", "--all"], source())[1]
    assert not data["meta"]["partial"] and any("different dates" in w for w in data["meta"]["warnings"]), data["meta"]
    print("[PASS] rural-urban differences keep their flags, dates and negative values")

    for argv, said in (
        (["new-builds", "--area", "Atlantis"], "no council"), (["rural-urban"], "no national figure"), (["rural-urban", "--area", "NZ"], "no council"),
        (["new-builds", "--all", "--area", "NZ"], "leave out"), (["new-builds", "--from", "2030"], "2025-06-30"), (["new-builds", "--from", "2025-06"], "YYYY"),
        (["new-builds", "--type", "caravans"], "invalid choice"), (["new-builds", "--from", "2024", "--to", "2020"], "no figures"),
    ):
        code, data = ask(argv, source())
        assert code == 2 and said in data["error"]["message"], (argv, data)
    code, data = ask(["rural-urban", "--area", "Dunedin", "--from", "2017", "--to", "2018"], source())
    assert code == 0 and data["results"] == [] and "2019-09-30" in data["meta"]["warnings"][0], data
    print("[PASS] unknown values are refused; years with no valuation are a successful empty answer that says why")

    code, data = ask(["new-builds", "--all"], source(edited("<v>5870.39</v>", "<v>-5</v>")))
    assert code == 0 and data["meta"]["partial"] and "Queenstown" in data["meta"]["skipped"][0], data["meta"]
    for old in ("rud_issue", "Price-Cost Ratio", "Price per square metre"):
        assert ask(["new-builds"], source(edited(f">{old}<", ">other<", "xl/sharedStrings.xml")))[0] == 6, old
    assert ask(["new-builds"], {**source(), "/assets/": BOOK[:3000]})[0] == 5
    assert ask(["new-builds"], {"/data-download": b"<html></html>"})[0] == 6
    periods.today = lambda: date(2027, 9, 1)
    assert ask(["new-builds"], source())[1]["meta"]["warnings"][0].startswith("STALE")
    print("[PASS] one odd cell is named; changed columns, cut-off files and old data are reported")

    failure_checks(["new-builds"], "/data-download")
    return run_contract_test(SKILL_DIR)


if __name__ == "__main__":
    raise SystemExit(main())
