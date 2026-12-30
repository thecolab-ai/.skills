#!/usr/bin/env python3
"""Check both schedule variants and reject incomplete comparisons."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
SUMMER = (DIR / "summer.html").read_text(encoding="utf-8")
TABLE = (DIR / "time.html").read_text(encoding="utf-8")
XML = ("<urlset>" + "".join(f"<url><loc>{cli.URL}{name}</loc><lastmod>{stamp}</lastmod></url>"
                           for name, stamp in zip(cli.PAGES, ("2026-07-05", "2026-10-09"))) + "</urlset>")


def invoke(code=None, *argv):
    output = io.StringIO()
    with redirect_stdout(output):
        actual = cli.main([*argv, "--json"])
    data = json.loads(output.getvalue())
    if code is not None:
        assert actual == code
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if actual:
        assert data["error"]["code"] == actual and not data["results"]
    return actual, data


def check_fixture():
    with patch.object(cli, "datetime") as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value.date.return_value = date(2026, 12, 23)
        invoke(2, "--day")
        assert not fetch.called
        fetch.side_effect = [XML, SUMMER, TABLE]
        _, data = invoke(0)
        assert data["meta"]["schedule_conflict"] and data["meta"]["latest_data"] == "2026-10-09"
        a, b = data["results"]
        assert a["return_times"][-1] == "4.00pm" and b["return_times"][-1] == "5.00pm"
        assert a["fares_nzd"][1] == "YOUTH $75 (Age 7 - 12)" and "fares_nzd" not in b
        for seq in ([XML, SUMMER, ""], [XML, SUMMER, TABLE * 2], [XML, SUMMER, TABLE[:-12]],
                    [XML, SUMMER.replace("ADULT", "CHILD"), TABLE],
                    [XML.replace("2026", "2999")], [XML, SUMMER, TABLE + '<a rel="next">'],
                    [XML, SUMMER, TABLE.replace("5.45am", "unknown schedule")],
                    [XML, SUMMER, TABLE.replace("KETETAHI", "VILLAGE")]):
            fetch.side_effect = seq
            invoke(6)
        for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                          (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = [XML, SUMMER, exc]
            assert invoke(code)[1]["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: divergent pages, dates and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", data["error"]["message"])
        return code
    assert all(r["return_times"] for r in data["results"]) and data["meta"]["total"] == 2
    print("[PASS] live shuttle pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
