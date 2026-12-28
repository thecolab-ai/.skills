#!/usr/bin/env python3
"""Offline verification of linked releases, data integrity and failures."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, TODAY, check, pdf, sample
from contract_test import run_contract_test


def breakdown():
    # Split the synthetic organ totals into kidneys (January) and lungs (February).
    pages = list(cli.pages(pdf()))
    registry, _, columns, *rows = pages[-1]
    for number, organs in [(13, ["Kidney", "Liver"]), (14, ["Heart", "Lung", "Pancreas"]),
                           (15, ["StomachIntestine"])]:
        page = [registry]
        if number == 13:
            page.append(["OrgansTransplantedbyOrganType"])
        for organ in organs:
            page.extend([[organ], columns])
            for name, jan, feb, _ in rows:
                first = jan if organ == "Kidney" else "0"
                second = feb if organ == "Lung" else "0"
                page.append([name, first, second, str(int(first) + int(second))])
        page.append(["footer", str(number)])
        pages.append(page)

    def read(source):
        with patch.object(cli, "pages", return_value=source):
            return sample("--by-organ", "--state", "Queensland")

    jan, feb, total = read(pages)["results"]
    assert jan["organs_by_type"]["kidney"] == 15 and feb["organs_by_type"]["lung"] == 6
    assert total["organs_by_type"] == dict(kidney=15, liver=0, heart=0, lung=6, pancreas=0, stomach_intestine=0)
    assert total["organs_transplanted"] == 21
    assert read(pages[:-1])["error"]["code"] == 6
    assert read(pages + pages[-1:])["error"]["code"] == 6
    for index, value in [(1, "OtherSection"), (2, "Heart"), (-1, "27")]:
        broken = deepcopy(pages)
        broken[-3][index] = [value]
        assert read(broken)["error"]["code"] == 6
    broken = deepcopy(pages)
    broken[-3][6] = ["QLD", "?", "0", "15"]
    partial = read(broken)
    assert partial["meta"]["skipped_state_series"] == ["kidney QLD"]
    assert partial["results"][-1]["organs_by_type"]["kidney"] is None
    with patch.object(cli, "lookup", return_value=partial), redirect_stdout(StringIO()) as output:
        assert cli.main(["--by-organ"]) == 0
    assert "kidney unknown" in output.getvalue() and "lung 6" in output.getvalue()
    # Even an incomplete set of organ types cannot exceed the published total.
    excess = deepcopy(broken)
    excess[-2][16] = ["QLD", "0", "7", "7"]  # Lung, February total is six.
    excess[-2][22] = ["AUSTRALIA", "0", "?", "?"]
    assert read(excess).get("error", {}).get("code") == 6
    # Both rows still sum correctly, but now conflict with the separate total organ table.
    broken[-3][6] = ["QLD", "14", "0", "14"]
    broken[-3][12] = ["AUSTRALIA", "35", "0", "35"]
    assert "Inconsistent organ totals" in read(broken)["error"]["message"]


def posting_dates():
    # The June and August 2026 records use these spellings on the publisher's pages.
    for issue, month, posted, stamp in [("June", 6, "7 July 2026", "20260707"),
                                        ("August", 8, "7 Sept 2026", "20260907")]:
        link = cli.PREFIX + issue.lower() + "-2026"
        page = SAMPLE["page"].replace("february", issue.lower()).replace("February", issue)
        page = page.replace("7 Mar 2026", posted).replace("20260307", stamp)
        url, published = cli.document(page, link, date(2026, month, 30 if month == 6 else 31),
                                      date(2026, 12, 27))
        assert published == date(2026, month + 1, 7)
        assert url == cli.ASSETS + stamp + "_ANZODMonthlyReport_2026" + issue + ".pdf"


def extra_row():
    pages = list(cli.pages(pdf()))
    # Do not silently drop the national row or ignore a second copy.
    for position, row in [(4, ["OTHER", "1", "0", "1"]), (12, ["AUSTRALIA", "9", "8", "17"])]:
        source = deepcopy(pages)
        source[1].insert(position, row)
        with patch.object(cli, "pages", return_value=source):
            assert sample().get("error", {}).get("code") == 6


def partial_total():
    pages = list(cli.pages(pdf()))
    del pages[1][4]  # Omit VIC and leave a national count below the known subtotal.
    pages[1][-1] = ["AUSTRALIA", "10", "6", "16"]
    with patch.object(cli, "pages", return_value=pages):
        assert sample().get("error", {}).get("code") == 6


def tests():
    check()
    posting_dates()
    extra_row()
    partial_total()
    full = sample("--state", "“New–South Wāles”", "--month", "YTD")
    assert full["results"] and full["results"] == sample("--state", "nsw", "--month", "year-to-date")["results"]
    assert full["results"][0]["period"] == "ytd" and "organs_by_type" not in full["results"][0]
    assert sample("--state", "Victoria", "--month", "2026–02")["results"][0]["state_of_donation"] == "VIC"
    assert sample("--state", "AUS", "--month", "Latest")["results"][0]["period"] == "2026-02"
    damaged = sample(raw=pdf("(NSW)-1000(1)", "(?)-1000(1)"))
    assert damaged["meta"]["skipped_state_series"] == ["actual_donors NSW"]
    assert damaged["results"][0]["actual_donors"] is None
    pages = list(cli.pages(pdf()))
    del pages[1][4]  # Missing VIC, QLD must keep its own counts.
    with patch.object(cli, "pages", return_value=pages):
        data = sample("--state", "QLD")
    assert data["meta"]["skipped_state_series"] == ["actual_donors VIC"]
    assert data["results"][0]["actual_donors"] == 15
    del pages[1][4]
    with patch.object(cli, "pages", return_value=pages):
        assert sample()["error"]["code"] == 6
    breakdown()
    assert sample(final_index="https://anzorrg.org.au/reports")["error"]["code"] == 6
    canonical = "https://anzorrg.org.au/reports/?type=monthly%20report&registry=anzod"
    assert sample(final_index=canonical)["results"]
    first = SAMPLE["index"].split("</html>")[0]
    older = SAMPLE["index"].replace("february", "january").replace("February", "January")
    marked = first.replace("<article>", "<article class=latest>") + older
    assert cli.latest(marked, TODAY)[1] == date(2026, 2, 28)
    for changed in [first.replace("article", "section"), first.replace("<article>", "<article hidden>"),
                    first.replace("</article>", ""), first.replace("https://anzorrg.org.au", "")]:
        assert sample(index=changed + older)["error"]["code"] == 6
    for flag, text in [("--state", "xx"), ("--month", "2026-00"), ("--month", "2026-03"), ("--month", " ")]:
        assert sample(flag, text)["error"]["code"] == 2
    for bad in [dict(index="</html>"), dict(index=SAMPLE["index"] * 2),
                dict(page=SAMPLE["page"].replace("20260307", "20260207")),
                dict(today=date(2026, 3, 6)), dict(raw=pdf()[:-5])]:
        assert sample(**bad)["error"]["code"] == 6
    assert "75 days" in sample(today=date(2026, 6, 1))["meta"]["note"]
    for old, new in [("February", "January"), ("(Jan)", "(Feb)"), ("(NT)", "(ACT)"),
                     ("TotalOrgansTransplanted", "Partial"), ("(22)-1200(6)", "(21)-1200(7)")]:
        assert sample(raw=pdf(old, new))["error"]["code"] == 6
    broken = pdf("(NSW)-1000(1)", "(NSW)-1000()")
    data = sample("--state", "NSW", raw=broken)
    assert data["meta"]["partial"] and data["meta"]["skipped_state_series"] == ["actual_donors NSW"]
    assert data["results"][0]["actual_donors"] is None and data["results"][0]["recipients"] == 2
    assert sample("--state", "QLD", raw=pdf("(21)", "(25)"))["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup([], TODAY)
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert not cli.age_warning(75)
    assert "This report is over 75 days old" in cli.age_warning(76)
    tests()
    print("[PASS] report dates, structure, state rows, totals and outages")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
