#!/usr/bin/env python3
"""Check repository contracts and run the offline rainfall fixtures."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch
from pathlib import Path

import cli
from smoke_test import SAMPLE, fixtures
from contract_test import audit_skill


def check_names_and_partial_rows():
    page = SAMPLE.read_text()
    north = ["--region", "north"]
    names = page.replace("Example Bridge", "Mount Example").replace("Example Hill", "Aoraki/ Mt Example")
    with patch.object(cli, "fetch_text", return_value=names):
        for phrase in ("Mt Example", "Mt. Example", "Mount Example"):
            assert cli.lookup(north + ["--site", phrase])["meta"]["returned"] == 2
        data = cli.lookup(north + ["--site", "Aoraki Mount Example"])
        row, = data["results"]
        assert row["site"] == "Aoraki/ Mt Example" and row["site_url"] == cli.BASE + "/sitedetails/102"
        with redirect_stdout(io.StringIO()) as out:
            cli.display(data)
        assert row["site_url"] in out.getvalue()
        assert cli.lookup(north + ["--site", "//"])["error"]["code"] == 2
    south = page.replace('="N"', '="S"').replace("101", "201").replace("102", "202")
    with patch.object(cli, "fetch_text", side_effect=[page, south.replace('="S"', '="N"')]):
        assert cli.lookup([])["error"]["code"] == 6
    for damaged in (page.replace('data-location="N"', 'data-location="S"', 1),
                    page.replace("<th><a", "<td><a", 1).replace("Bridge</a></th>", "Bridge</a></td>"),
                    page.replace('data-region-origin="N"', 'data-region-origin="S"', 1)):
        with patch.object(cli, "fetch_text", return_value=damaged):
            data = cli.lookup(north)
            assert data["meta"]["omitted_count"] == 1 and data["meta"]["partial"]
            assert data["meta"]["omitted"][0]["site"] == "Example Bridge"
            assert [r["site_id"] for r in data["results"]] == ["102"]
            assert cli.lookup(north + ["--site", "101"])["error"]["code"] == 6


def check_regional_omissions():
    north = SAMPLE.read_text()
    south = north.replace('="N"', '="S"').replace("101", "201").replace("102", "202").replace("31-Dec", "32-Dec")
    for args, returned in [(["--site", "101"], 1), ([], 2)]:
        with patch.object(cli, "fetch_text", side_effect=[north, south]):
            data = cli.lookup(args)
            assert data["meta"]["partial"] and data["meta"]["returned"] == returned
            assert [row["site_id"] for row in data["meta"]["omitted"]] == ["201", "202"]
    with patch.object(cli, "fetch_text", side_effect=[north, south]):
        assert cli.lookup(["--site", "201"])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=south):
        assert cli.lookup(["--region", "south"])["error"]["code"] == 6


def check_substrings():
    page = SAMPLE.read_text().replace("Example Hill", "Aoraki/ Mt Example")
    with patch.object(cli, "fetch_text", return_value=page):
        data = cli.lookup(["--region", "north", "--site", "/"])
        assert [x["site_id"] for x in data["results"]] == ["102"]


def check_pagination():
    pager = '<tfoot><button data-page="2">Next</button></tfoot>'
    with patch.object(cli, "fetch_text", return_value=SAMPLE.read_text().replace("</table>", pager + "</table>")):
        assert cli.lookup(["--region", "north"])["error"]["code"] == 6


def check_links():
    bad = SAMPLE.read_text().replace("Example Bridge</a>", "</a>Example Bridge")
    with patch.object(cli, "fetch_text", return_value=bad):
        data = cli.lookup(["--region", "north"])
        assert data["meta"]["omitted_count"] == 1 and data["meta"]["returned"] == 1
        assert cli.lookup(["--region", "north", "--site", "101"])["error"]["code"] == 6


def check_redirects():
    url = cli.BASE + "/RainfallList/NORTH"
    args = ["--region", "north"]
    body = SAMPLE.read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "text/html", url + "/"
        assert "error" not in cli.lookup(args)
        for final in (url.rsplit("/", 1)[0], url + "?page=2"):
            fetch.return_value = body, "text/html", final
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_regional_omissions()
    check_substrings()
    check_pagination()
    check_links()
    check_names_and_partial_rows()
    check_redirects()
    paged = SAMPLE.read_text().replace("</table>", '<link rel="next" href="?page=2"/></table>')
    with patch.object(cli, "fetch_text", return_value=paged):
        assert cli.lookup(["--region", "north"])["error"]["code"] == 6
    import re
    page = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", SAMPLE.read_text(), flags=re.S)
    with patch.object(cli, "fetch_text", return_value=page):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", side_effect=[SAMPLE.read_text(), page]):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=SAMPLE.read_text().replace("/101", "/")):
        assert cli.lookup(["--region", "north", "--site", "101"])["error"]["code"] == 6
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("rainfall windows, timestamps and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
