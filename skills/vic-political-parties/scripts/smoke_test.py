#!/usr/bin/env python3
"""Verify the VEC party register extract and live page."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def fixtures():
    def check(code, name=None, page=PAGE, today=date(2026, 12, 23)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
            data = cli.lookup([name] if name is not None else [], today)
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        return data

    result = check(0)
    assert result["meta"]["latest_data"] == "2026-11-04" and not result["meta"]["partial"]
    assert result["meta"]["total"] == len(result["results"]) == 4
    first = check(0, "NOW - Sustainable")["results"][0]
    assert first["first_registered"] == "2018-07-24" and first["re_registered"] == "2024-11-14"
    assert first["abbreviated_name"] == "Sustainable Australia Party"
    assert check(0, "on")["results"][0]["name"] == "One Nation Victoria"
    assert check(0, "TWP")["results"][0]["abbreviated_name"] == "West"
    other = check(0, "democrats")["results"][0]
    assert all(other[key] is None for key in ("acronym", "abbreviated_name", "re_registered"))
    for query in ("", " ?", "nonsense", "ocr", "\u0304"):
        check(2, query)
    for damaged in (PAGE.replace("31 May 2018", "31 May 2028"), PAGE.replace("31 May 2018", "31 April 2018"),
                    PAGE.replace("Acronym: ON", "Acronym: "), PAGE.replace("Acronym: ON", "Acronym: &#xfffd;"),
                    PAGE.replace("One Nation Victoria", "<del>One Nation Victoria</del>")):
        result = check(0, page=damaged)
        assert len(result["results"]) == 3 and result["meta"]["skipped_count"] == 1
        check(6, "on", damaged)
    duplicate = PAGE.replace("The West Party", "One Nation Victoria")
    assert check(0, page=duplicate)["meta"]["skipped_count"] == 2
    assert check(0, today=date(2027, 4, 1))["meta"]["stale"]
    table = PAGE[PAGE.index("<table"):PAGE.index("</table>") + 8]
    for tag in ("template", "script", "style", "noscript"):
        inactive = f"<{tag}>{table}</{tag}>"
        check(6, page=PAGE.replace(table, inactive))
        assert check(0, page=PAGE.replace(table, inactive + table))["meta"]["total"] == 4
    check(6, page=PAGE.replace(table, "<template><template></template>" + table + "</template>"))
    for wrapper in ("section hidden", 'div style="display:none"', 'div style="VISIBILITY: hidden !important"',
                    'section class="d-none"', 'div hidden="hidden"'):
        inactive = f"<{wrapper}><div>{table}</div></{wrapper.split()[0]}>"
        check(6, page=PAGE.replace(table, inactive))
        assert check(0, page=PAGE.replace(table, inactive + table))["meta"]["total"] == 4
    for bad in ("", PAGE[:-8], PAGE + '<a rel="next">', PAGE.replace("Registered officer", "Officer"),
                PAGE.replace("2026-11-04", "2027-01-01")):
        check(6, page=bad)
    check(4, page=cli.nzfetch.Blocked("403"))
    check(5, page=cli.nzfetch.FetchError("timeout"))
    assert check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: names, dates, missing attributes and network failures")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["results"] and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "parties")
