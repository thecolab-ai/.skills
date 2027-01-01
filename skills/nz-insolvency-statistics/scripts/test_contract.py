#!/usr/bin/env python3
"""Offline tests using trimmed tables with synthetic counts."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
BANK = (SKILL / "tests/fixtures/bankruptcy.html").read_text(encoding="utf-8")
NAP = (SKILL / "tests/fixtures/applications.html").read_text(encoding="utf-8")


def read(body=BANK, kind="bankruptcy", year="2026", *args):
    with patch.object(cli, "fetch_text", side_effect=[body]), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)):
        return cli.run([kind, year, *args, "--json"])


def fixtures():
    url = cli.URL + "/" + cli.SOURCES["bankruptcy"][0]
    for final, code in ((url.rstrip("/") + "/", 0), (url.rstrip("/") + "/maintenance", 6)):
        reply = BANK.encode(), "text/html", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), patch.object(
                cli.nztime, "now", return_value=datetime(2026, 12, 23)):
            data = cli.run(["bankruptcy", "2026"])
        assert data.get("error", {}).get("code", 0) == code
    paged = BANK.replace("</html>", '<link rel = "nofollow next" href="?page=2"></html>')
    assert read(paged)["error"]["code"] == 6
    out = read()
    rows = out["results"]
    assert len(rows) == 12 and rows[0]["month"] == "2026-07" and rows[-1]["month"] == "2027-06"
    assert rows[1]["counts"]["Total"] == 12 and rows[1]["counts"]["Sub-total"] == 9
    meta = out["meta"]
    assert meta["published_totals"]["Total"] == 24 and meta["totals_differ_from_visible_months"] == ["Total"]
    assert meta["latest_data"] == "2026-08" and meta["partial"] and meta["paging_complete"]
    assert meta["page_age_days"] == 104 and meta["months_with_data"] == 2
    assert rows[2]["counts"]["Total"] is None
    nap = read(NAP, "nap")
    assert nap["results"][0]["counts"] == {"Accepted": 9, "Rejected": 2}
    assert nap["results"][1]["counts"]["Rejected"] is None
    assert nap["meta"]["latest_data"] == "2026-07"
    dro = NAP.replace("No Asset Procedure", "Debt Repayment Order")
    old = read(dro, "dro", "2025")
    assert not old["meta"]["partial"] and old["results"][6]["counts"]["Rejected"] == 0
    assert old["results"][6]["month"] == "2026-01"
    reversed_years = dro.replace("2025 to 2026", "2024 to 2025").replace("2026 to 2027", "2023 to 2024")
    assert read(reversed_years, "dro", "2023")["results"][0]["counts"]["Accepted"] == 9


def selections():
    for value in ("2025–26", "2025/2026", "2025 - 2026"):
        assert read(NAP, "NAP", value)["results"] == read(NAP, "nap", "2025")["results"]
    for value in ("2026/28", "2025-25", "2026/2"):
        assert read(year=value)["error"]["code"] == 2
    assert read(NAP, "nap", "2025", "--court", "Auckland")["error"]["code"] == 2
    assert read(BANK, "bankruptcy", "2026", "--court", " ’ ")["error"]["code"] == 2
    row = "<tr><td>Whangarei</td><td>2</td>" + "<td></td>" * 11 + "<td>2</td></tr>"

    def by_court(markup, label="“Whāngārei”"):
        page = BANK.replace("<tr><td><strong> Sub-total", markup + "<tr><td><strong> Sub-total")
        return read(page, "bankruptcy", "2026", "--court", label)

    selected = by_court(row)
    assert selected["meta"]["court"] == "Whangarei"
    assert selected["results"][0]["counts"] == selected["meta"]["published_totals"] == {"Whangarei": 2}
    assert selected["results"][1]["counts"] == {"Whangarei": None}
    blank = by_court(row.replace(">2<", "><"))
    assert blank["meta"]["months_with_data"] == 0 and "latest_data" not in blank["meta"]
    assert blank["meta"]["partial"] and len(blank["results"]) == 12
    for bad in (by_court(row * 2), by_court(row, "Total"), by_court(row, "Auckland")):
        assert bad["error"]["code"] == 6


def damaged_rows():
    for page, name in ((BANK.replace(">12<", ">-1<"), "Total"),
                       (BANK.replace("<td>7</td>", ""), "Debtor applications"),
                       (BANK.replace("7</td>", "7", 1), "Debtor applications")):
        out = read(page)
        meta = out["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == [name]
        assert meta["published_totals"][name] is None
        assert out["results"][0]["counts"]["Sub-total"] == 11
        assert all(r["counts"][name] is None for r in out["results"])
    for value in ("?", "�"):
        nap = read(NAP.replace(">3<", f">{value}<", 1), "nap", "2025")
        meta = nap["meta"]
        assert meta["partial"] and meta["skipped"] == ["July"] and meta["skipped_count"] == 1
        assert meta["returned"] == 11 and nap["results"][0]["month"] == "2025-08"
        assert meta["published_totals"]["Accepted"] == 36
        assert not meta["totals_differ_from_visible_months"]
        assert meta["totals_comparison_incomplete"]
    # Older NAP layouts have a spare rightmost cell. One missing cell
    # should quarantine only that month, not invalidate the entire year.
    older = NAP.replace("</tr>", "<td></td></tr>").replace("<td>3</td>", "<td>3", 1)
    assert read(older, "nap", "2025")["meta"]["skipped"] == ["July"]
    missing = read(NAP.replace("<td>3</td>", "", 1), "nap", "2025")
    assert missing["meta"]["skipped"] == ["July"]


def hostile():
    for bad in ("", BANK.replace("</html>", "Service unavailable</html>"),
                BANK.replace("</html>", '<a href="?page=2">Next</a></html>'),
                BANK.replace("</html>", "Service <b>unavailable</b></html>"),
                BANK[:-12], BANK.replace("Jul 2026", "Jul 2025"), BANK.replace("Jan 2027", "Jan 2026"),
                BANK.replace("Sub-total", "Unknown"),
                BANK.replace("10 September", "31 December"), BANK.replace("10 September", "10 June"),
                BANK.replace("Total", "Partnership")):
        result = read(bad)
        assert not result["results"] and result["error"]["code"] == 6
    for bad in (NAP.replace("Accepted", "Other"), NAP.replace("July", "May"), NAP.replace("9</td>", "</td>").replace("2</td>", "</td>"),
                NAP.replace('colspan="2"', 'colspan="1"'), NAP.replace("2025 to 2026", "2026 to 2027")):
        assert read(bad, "nap")["error"]["code"] == 6
    assert read(kind="other")["error"]["code"] == 2
    assert read(year="2027")["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = read(exc)
        assert failure["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    selections()
    damaged_rows()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
