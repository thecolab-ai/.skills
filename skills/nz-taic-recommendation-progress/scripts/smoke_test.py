#!/usr/bin/env python3
"""Saved report pages first (fonts and pictures removed), then one bounded live question."""
from copy import deepcopy
from functools import lru_cache
from unittest.mock import patch

from harness import ask, check_envelope, check_failures, cli, live, load

cli.report.read = lru_cache(cli.report.read)  # the same saved PDFs are read many times
LIST = "field_publication_type=383"
NEWEST, FIRST = load("report-2026.pdf"), load("report-2022.pdf")


def page(name: str) -> bytes:
    return f'<html><a href="/sites/default/files/{name}.pdf">Recommendations Report</a></html>'.encode()


SITE = {LIST: load("list-1.html"), LIST + "&page=1": load("list-2.html"), "30-june-2026": page("new"), "30-june-2022": page("old"),
        "new.pdf": NEWEST, "old.pdf": FIRST}
DOWN = {f"30-june-{y}": cli.nzfetch.FetchError("timed out") for y in (2023, 2024, 2025)}


def check_fixture():
    code, data = ask("reports", replies=SITE)
    check_envelope(code, data)
    assert data["meta"]["count"] == 14 and data["results"][0]["period_end"] == "2026-06-30" and data["results"][-1]["period_end"] == "2017-06-30"
    assert [r["period_end"][:4] for r in data["results"] if r["status_per_recommendation"]] == ["2026", "2025", "2024", "2023", "2022"]

    code, data = ask("status", replies=SITE)
    check_envelope(code, data)
    rows = {(r["agency"][:8], r["number"]): r for r in data["results"]}
    assert data["meta"]["count"] == len(rows) == 82 and data["meta"]["latest_data"] == "2026-06-30" and not data["meta"]["partial"]
    done = rows["Civil Av", "029/23"]
    assert (done["status"], done["previous_status"], done["issued"], done["inquiry"]) == ("Implemented", "Being implemented", "2023-09-27", "AO-2021-003")
    # The report disagrees with itself and leaves cells blank. Both are passed on, not settled.
    odd = rows["Civil Av", "045/25"]
    assert odd["status"] == "Accepted" and odd["status_in_response"] == "Under consideration" and "EASA" in odd["response"]
    assert rows["Ministry", "003/23"]["status"] is None and rows["Ministry", "003/23"]["previous_status"] == "Being implemented"
    assert any("says 12 but its table lists 10" in w for w in data["meta"]["warnings"]) and any("leaves it blank" in w for w in data["meta"]["warnings"])
    # One joint recommendation, two agencies, two answers.
    assert rows["Ministry", "042/25"]["status"] == "Partially accepted / Partially under consideration"
    assert rows["Civil Av", "042/25"]["status"] == "Being implemented"
    # Rows that run over a page, and recipients named on a line of their own.
    assert rows["Rail sec", "011/26"]["recipient"] == "KiwiRail" and rows["Rail sec", "012/26"]["status"] == "Under Consideration"
    assert rows["Rail sec", "002/26"]["recipient"] == "Waka Kotahi NZTA" and rows["Rail sec", "002/26"]["status"] == "Accepted and implemented"
    assert rows["Rail sec", "001/26"]["response"].startswith("On 13 March 2026, KiwiRail replied:")

    code, data = ask("status", "--agency", "caa", "--status", "implemented", replies=SITE)
    assert {r["number"] for r in data["results"]} == {"029/23", "001/23"} and not any("Rail" in w for w in data["meta"]["warnings"])
    code, data = ask("status", "--recipient", "kiwirail", "--inquiry", "RO-2023-104", replies=SITE)
    assert {r["number"] for r in data["results"]} == {"018/24", "019/24"}
    code, data = ask("status", "--agency", "caa", "--status", "rejected", replies=SITE)
    check_envelope(code, data)
    assert code == 0 and data["results"] == []

    code, data = ask("status", "--year", "2022", replies=SITE)
    old = {(r["agency"][:8], r["number"]): r for r in data["results"]}
    assert data["meta"]["count"] == 69 and old["Rail sec", "012/21"]["status"] == "Accepted / Accepted"  # KiwiRail and NZTA each answered
    assert old["Rail sec", "007/21"]["status"] is None and old["Maritime", "007/11"]["status"] == "Rejected"

    # A history is partial when some of the reports cannot be read.
    code, data = ask("recommendation", "013/20", replies={**SITE, **DOWN})
    check_envelope(code, data)
    assert code == 0 and [r["period_end"][:4] for r in data["results"]] == ["2026", "2022"]
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 3 and data["meta"]["reports_read"] == ["2026-06-30", "2022-06-30"]
    code, data = ask("recommendation", "001/26", replies=SITE)
    assert code == 0 and data["meta"]["count"] == 1 and not data["meta"]["partial"]
    code, data = ask("recommendation", "036/26", replies=SITE)  # went to a European regulator
    check_envelope(code, data)
    assert code == 0 and data["results"] == [] and "does not show whether it was carried out" in data["meta"]["warnings"][0]
    code, data = ask("recommendation", "007/11", replies={**SITE, **DOWN})
    assert any("last reported on 2022-06-30" in w for w in data["meta"]["warnings"])

    assert not any("Later reports leave it out" in w for w in data["meta"]["warnings"])
    code, data = ask("recommendation", "001/26", replies=SITE)
    assert any("says 12 but its table lists 10" in w for w in data["meta"]["warnings"])
    code, data = ask("reports", replies={LIST: b'<output class="results-count"><b>0</b> of <b>0</b> results</output>'})
    assert code == 0 and data["results"] == [] and "latest_data" not in data["meta"]
    code, data = ask("recommendation", "029/23", replies={**SITE, **DOWN, "new.pdf": cli.nzfetch.Blocked("challenge")})
    assert code == 4
    assert cli.report.when("27-September-23") == "2023-09-27"
    read = cli.report.read

    def damaged(data):
        found = deepcopy(read(data))
        found["tables"][2]["rows"][0]["issued"] = "soon"
        return found

    with patch.object(cli.report, "read", side_effect=damaged):
        code, data = ask("status", replies=SITE)
    assert code == 0 and data["meta"]["partial"] and data["meta"]["count"] == 81 and "045/25" in data["meta"]["skipped"][0]

    for bad in (["recommendation", "29/23"], ["recommendation", "AO-2021-003"], ["status", "--year", "2020"], ["status", "--year", "2031"],
                ["status", "--agency", "police"], ["status", "--status", "done"]):
        code, data = ask(*bad, replies=SITE)
        assert code == 2, (bad, data)
        check_envelope(code, data)
    code, data = ask("status", "--year", "2020", replies=SITE)
    assert "recommendations-report-30-june-2020" in data["error"]["message"]
    for body in (FIRST, NEWEST[:20000], b"%PDF-1.7 nothing"):  # another year's report, or a damaged one
        code, data = ask("status", replies={**SITE, "new.pdf": body})
        assert code == 6, data
    check_failures(["reports"], LIST)
    check_failures(["status"], "30-june-2026", SITE)
    check_failures(["status"], "new.pdf", SITE)


def main():
    check_fixture()
    print("[PASS] fixture: report list, tables, joint and blank answers, history, totals, damage and failures")

    def check(data):
        assert data["results"] and data["results"][0]["status"] == "Implemented" and data["results"][0]["agency"] == "Civil Aviation Authority"

    return live("latest CAA answer on 029/23", ["status", "--agency", "caa", "--inquiry", "AO-2021-003", "--status", "implemented", "--year", "2026"], check)


if __name__ == "__main__":
    raise SystemExit(main())
