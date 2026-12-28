#!/usr/bin/env python3
"""Check live export parsing, totals, partial years and refusals offline."""
import calendar
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, SHEET, check_fixture, workbook


def cases():
    check_fixture()
    page = "<html>" + SAMPLE["link"] + "</html>"

    def reply(url, **opts):
        if url == cli.PAGE:
            return page.encode(), "", url
        if isinstance(body, Exception):
            raise body
        return body, "", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), patch.object(cli, "SIZE", 2):
        with patch.dict(SAMPLE, strings=["Türkiye" if x == "Malaysia" else x for x in SAMPLE["strings"]]):
            body = workbook()
            result = cli.request(["--country", "Turkiye"])
            assert result["meta"]["total_head"] == 142 and result["results"][0]["country"] == "Türkiye"
        with patch.dict(SAMPLE, strings=["Goat" if x == "Goats" else x for x in SAMPLE["strings"]]):
            body = workbook()
            assert cli.request(["--species", "Goat"])["meta"]["total_head"] == 1404
        body = workbook()
        data = cli.request(["--period", "2021"])
        meta = data["meta"]
        assert meta["total_head"] == 1570 and meta["partial_period"] and meta["stale"]
        assert meta["next_page"] == 2 and meta["total"] == 3
        last = cli.request(["--page", "2"])
        assert last["meta"]["paging_complete"] and last["results"][0]["head"] == 24
        args = ["--period", "2021-01", "--species", "GOATS", "--state", "nsw", "--end-use", "Breeder"]
        data = cli.request(args)
        assert not data["meta"]["partial_period"] and data["meta"]["total_head"] == 1404
        assert cli.request(["--period", "2021–01", "--species", "“Gōat”"])["meta"]["total_head"] == 1404
        assert cli.request(["--period", "2021-"])["error"]["code"] == 2
        fy = cli.request(["--financial-year", "2020–21", "--species", "alpaca"])
        assert fy["meta"]["total_head"] == 24 and fy["meta"]["partial_period"]
        assert fy["meta"]["period"] == "2020-21" and fy["meta"]["period_type"] == "financial_year"
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["--financial-year", "2020-21"]) == 0
            assert "FY 2020-21 (partial) 1570 head" in out.getvalue()
        for args in (["--financial-year", "2020-22"], ["--period", "2021", "--financial-year", "2020-21"]):
            assert cli.request(args)["error"]["code"] == 2
        # A July to June selection excludes the preceding months, even in a workbook starting in January.
        table = {9: ["All Livestock Exports 2021 to 2022"], 10: ["correct as at 30 June 2022"]}
        for i in range(18):
            year, month = 2021 + i // 12, 1 + i % 12
            table[13 + i] = ["NSW", "Sydney", "Malaysia", "Air", "Goats", "Breeder", "2",
                             calendar.month_abbr[month], str(year), "2020-21" if i < 6 else "2021-22"]
        with patch.object(cli, "sheet", return_value=table):
            fy = cli.request(["--financial-year", "2021-22"])
            assert fy["meta"]["total_head"] == 24 and fy["meta"]["total"] == 12
            assert not fy["meta"]["partial_period"] and fy["results"][0]["month"] == "2021-07"
            assert cli.request(["--financial-year", "2020-21"])["meta"]["partial_period"]
            table[19][6] = ""
            assert cli.request(["--financial-year", "2021-22"])["meta"]["total_head"] is None
        for args in (["--page", "3"], ["--period", "2021-13"], ["--mode", "road"],
                     ["--country", "unknown"], ["--period", "2005"], ["--port", ""]):
            assert cli.request(args)["error"]["code"] == 2
        page = '<html>' + SAMPLE["link"] + '<a rel="next" href="?page=2">More</a></html>'
        assert cli.request([])["error"]["code"] == 6
        page = '<html>' + SAMPLE["link"]
        assert cli.request([])["error"]["code"] == 6
        page = "<html>" + SAMPLE["link"] * 2 + "</html>"
        assert cli.request([])["error"]["code"] == 6
        page = "<html>" + SAMPLE["link"] + "</html>"
        for body in (b"", workbook()[:-16], workbook(SHEET.replace("C12:L15", "C12:L16")),
                     workbook(SHEET.replace('r="C12"', 'r="D12"')),
                     workbook(as_of="28 February 2021"),
                     workbook(SHEET.replace('r="15"', 'r="14"'))):
            assert cli.request([])["error"]["code"] == 6
        for replacement in ("", "bad"):
            body = workbook(SHEET.replace(">142<", f">{replacement}<"))
            partial = cli.request([])
            assert len(partial["results"]) == 2 and partial["meta"]["total_head"] is None
            assert partial["meta"]["partial"] and "Sydney" in str(partial["warnings"])
            assert cli.request(["--species", "Goats"])["meta"]["total_head"] == 1404
            assert cli.request(["--country", "Malaysia"])["error"]["code"] == 6
        for damaged in (SHEET.replace('<row r="13">', '<row r="13"><c r="I13"><v>9</v></c>'),
                        SHEET.replace('<row r="13">', '<row r="13"><c r="I13"/>'),
                        SHEET.replace('<c r="J13"', '<c r="I13"/><c r="J13"'),
                        re.sub('<row r="13">.*?</row>', '<row r="13"/>', SHEET, flags=re.S)):
            body = workbook(damaged)
            partial = cli.request([])
            assert partial["meta"]["omitted"] == 1 and partial["meta"]["total_head"] is None
            assert len(partial["results"]) == 2 and "row 13" in partial["warnings"][0]
        body = workbook(SHEET.replace(">21<", ">19<").replace(">22<", ">20<"))
        conflict = cli.request([])
        assert conflict["meta"]["omitted"] == 2 and conflict["meta"]["total_head"] is None
        assert [r["head"] for r in conflict["results"]] == [142]
        assert all(f"row {i} (Sydney" in str(conflict["warnings"]) for i in [14, 15])
        assert cli.request(["--country", "Malaysia"])["meta"]["total_head"] == 142
        assert cli.request(["--species", "goat"])["error"]["code"] == 6
        repeated = SHEET.replace(">21<", ">19<").replace(">22<", ">20<")
        for quantity in ("1404", "24"):
            body = workbook(repeated.replace(f">{quantity}<", ">bad<"))
            conflict = cli.request([])
            assert [r["head"] for r in conflict["results"]] == [142]
            assert conflict["meta"]["omitted"] == 2 and conflict["meta"]["total_head"] is None
            assert cli.request(["--country", "Malaysia"])["meta"]["total_head"] == 142
        # If every group is omitted, the error still needs to identify the bad rows.
        body = workbook(repeated.replace(">142<", ">bad<"))
        failure = cli.request([])["error"]
        assert failure["code"] == 6 and "row 14" in failure["message"] and "row 15" in failure["message"]
        for error, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                            (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            body = error
            data = cli.request([])
            assert data["error"]["code"] == code and not data["results"]
            if error.retry_after:
                assert data["error"]["retry_after"] == "45"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_redirects():
    source = ("<html>" + SAMPLE["link"] + "</html>").encode(), "", cli.PAGE + "/"
    url = cli.download(SAMPLE["link"])
    for final, expected in ((url, 0), (url.replace("2026", "2024"), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[source, (workbook(), "", final)]):
            assert cli.request([]).get("error", {}).get("code", 0) == expected


if __name__ == "__main__":
    check_redirects()
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
