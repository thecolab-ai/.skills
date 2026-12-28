#!/usr/bin/env python3
"""Check timetable and directory integrity offline."""
import json
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture


def cases():
    page = check_fixture()
    xml = f'<urlset xmlns="http://{cli.SITEMAP_SCHEMA}">' + "".join(
        f"<url><loc>{cli.BASE}{s}/example-name</loc><lastmod>2026-01-01</lastmod></url>"
        for s in cli.STATES) + "</urlset>"
    with patch.object(cli, "fetch", return_value=xml) as fetch:
        for args in (["list", "--state", "ZZ"], ["hours", "../sample"], ["list", "--match", " "]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        result = cli.request(["list", "--state", "NSW", "--match", "example NAME"])
        assert result["meta"]["total"] == 8 and result["meta"]["returned"] == 1
        assert result["results"][0]["branch"] == "nsw/example-name"
        for phrase in ("Nando’s Exāmple–Name", "examplename"):
            assert cli.request(["list", "--state", "nsw", "--match", phrase])["results"] == result["results"]
        fetch.return_value = xml.replace("wa/example-name", "wa/exampleplace").replace("nt/example-name", "nt/abc-st-12")
        for phrase, branch in (("Example Place", "wa/exampleplace"), ("12 ABC St", "nt/abc-st-12")):
            row, = cli.request(["list", "--match", phrase])["results"]
            assert row["branch"] == branch
        assert cli.request(["list", "--match", "Nando’s"])["error"]["code"] == 2
        fetch.return_value = xml.replace("vic/example-name", "vic/bourke-st-79-85")
        for phrase in ("79-85 Bourke St", "Nando’s 79–85 Bōurke St", "Bourke St 79-85"):
            row, = cli.request(["list", "--match", phrase])["results"]
            assert row["branch"] == "vic/bourke-st-79-85"
        fetch.return_value = xml
        assert cli.request(["list", "--match", "unknown"])["error"]["code"] == 2
        branch = f"<url><loc>{cli.BASE}wa/example-name</loc><lastmod>2026-01-01</lastmod></url>"
        for replacement in (branch + branch, branch.replace("2026-01-01", "2026-02-31"),
                            branch.replace("2026-01-01", "2099-12-23"),
                            branch.replace("lastmod", "unknown"), branch.replace("example-name", "bad+name")):
            fetch.return_value = xml.replace(branch, replacement)
            full = cli.request(["list"])
            assert len(full["results"]) == 7 and full["meta"]["partial"]
            assert full["meta"]["skipped_count"] == 1 and "wa/" in full["meta"]["skipped"][0]
            assert full["meta"]["total"] == 8
            subset = cli.request(["list", "--state", "nt"])
            assert subset["meta"]["partial"] and subset["results"][0]["branch"] == "nt/example-name"
            miss = cli.request(["list", "--state", "wa"])
            assert miss["error"]["code"] == 6 and "incomplete" in miss["error"]["message"]
            assert miss["meta"]["skipped_count"] == 1
        for broken in ("", xml[:-2], xml.replace("wa/", "sa/"), xml.replace("urlset", "sitemapindex")):
            fetch.return_value = broken
            assert cli.request(["list"])["error"]["code"] == 6
        for before, after in (("Monday", "Tuesday"), ("09:30", "28:45"), ("Closed", "09:00"),
                              ("wa/example", "wa/different"), ("streetAddress", "road"), ("</html>", ""),
                              ("Public holidays", "unknown"), ('"opens"', '"validFrom":"2026-01-01","opens"')):
            fetch.return_value = page.replace(before, after, 1)
            failure = cli.request(ARGS)
            assert failure["error"]["code"] == 6 and not failure["results"]
        nt = page.replace("wa/example", "nt/example").replace('"WA"', '"NT"')
        for code in ("810", "830", "0810"):
            fetch.return_value = nt.replace("6000", code)
            row, = cli.request(["hours", "nt/example"])["results"]
            assert row["postcode"] == code.zfill(4) and len(row["hours"]) == 8
        for bad, args in ((nt.replace("6000", "610"), ["hours", "nt/example"]),
                          (page.replace("6000", "810"), ARGS)):
            fetch.return_value = bad
            assert cli.request(args)["error"]["code"] == 6
        fetch.return_value = page.replace("1 Sample St", "Shop 1 &amp; 2")
        assert cli.request(ARGS)["results"][0]["street"] == "Shop 1 & 2"
        section = ('<p>Facilities</p></div><div><div><svg aria-label="tick"><title>Tick</title></svg></div>'
                   '<p color="black">Wheelchair Access</p></div><table><th>Opening Hours</th></table>')
        fetch.return_value = page.replace('"address":', '"telephone":"1300 111 222","address":').replace(
            "</html>", section + "</html>")
        row, = cli.request(ARGS)["results"]
        assert row["telephone"] == "1300 111 222" and row["facilities"] == ["Wheelchair Access"]
        out = io.StringIO()
        with redirect_stdout(out):
            assert cli.main(["hours", "wa/example"]) == 0
        assert "1300 111 222" in out.getvalue() and "Wheelchair Access" in out.getvalue()
        good = fetch.return_value
        fetch.return_value = good.replace('aria-label="tick"', 'aria-label="cross" data-aria-label="tick"').replace(
            "1300 111 222", "1-------1")
        row, = cli.request(ARGS)["results"]
        assert row["telephone"] is None and row["facilities"] is None
        fetch.return_value = good.replace("Wheelchair Access", "&nbsp;")
        assert cli.request(ARGS)["results"][0]["facilities"] is None
        fetch.return_value = good
        fetch.return_value = fetch.return_value.replace('"tick"', '"cross"').replace("1300 111 222", "unknown")
        row, = cli.request(ARGS)["results"]
        assert row["telephone"] is None and row["facilities"] is None
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        error = cli.request(ARGS)["error"]
        assert error["code"] == 4 and error["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        missing = cli.nzfetch.UnexpectedReply("HTTP 404")
        missing.status = 404
        fetch.side_effect = missing
        assert cli.request(ARGS)["error"]["code"] == 2
        assert cli.request(["list"])["error"]["code"] == 6
        missing.retry_after = "30"
        assert cli.request(ARGS)["error"]["code"] != 2
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


def check_empty():
    empty = f'<urlset xmlns="http://{cli.SITEMAP_SCHEMA}">' + "".join(
        f"<url><loc>{cli.BASE}{s}</loc></url>" for s in cli.STATES) + "</urlset>"
    with patch.object(cli, "fetch", return_value=empty):
        assert cli.request(["list", "--state", "WA"])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=empty.replace("wa</loc>", "wa/new</loc>")):
        assert cli.request(["list"])["error"]["code"] == 6


def check_redirects():
    page = check_fixture().encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page, "", cli.BASE + "wa/example/")):
        assert len(cli.request(ARGS)["results"]) == 1
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page, "", cli.BASE)):
        assert cli.request(ARGS)["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("directory_and_timetable")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
