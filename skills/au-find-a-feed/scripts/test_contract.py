#!/usr/bin/env python3
"""Offline Find a Feed contract and failure cases."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import FIXTURES, check_fixture


def check_cases():
    page = check_fixture()
    category = (FIXTURES / "category.html").read_text()
    args = ["list", "food-pantries"]
    lookup = ["details", "food-pantries/west-town"]
    with patch.object(cli, "fetch", return_value=category) as fetch:
        assert cli.request(["details", "food-pantries/../"])["error"]["code"] == 2
        assert cli.request(["list", "unknown"])["error"]["code"] == 2
        fetch.assert_not_called()
        result = cli.request(args + ["--match", "OTHER"])
        assert result["meta"]["page_total"] == 2 and result["meta"]["returned"] == 1
        assert result["results"][0]["id"] == "bill-crews-foundation/other-town"
        assert cli.request(args + ["--match", "absent"])["error"]["code"] == 2
        fetch.return_value = category.replace("West Town ACT.", "Kāinga–Road, O’Neill ACT 2600.")
        for term in ("kainga road", "O'Neill", "2600"):
            result = cli.request(args + ["--match", term])
            assert [row["id"] for row in result["results"]] == ["food-pantries/west-town"]
        intro = '<p class="mt-6 text-xl leading-8">Meals &amp; food parcels.</p>'
        fetch.return_value = page.replace("</h1>", "</h1>" + intro)
        assert cli.request(lookup)["results"][0]["description"] == "Meals & food parcels."
        fetch.return_value = category.replace("Food &amp;", "Café &amp;").replace("Food parcels", "Cafe")
        for query in ("Cafe", "CAFÉ", "cafe\u0301"):
            assert len(cli.request(args + ["--match", query])["results"]) == 2
        assert cli.request(args + ["--match", "\u0301"])["error"]["code"] == 2
        fetch.return_value = category.replace("Thursday at noon. West Town ACT.", "")
        result = cli.request(args + ["--match", "Other  Town - Food"])
        assert result["meta"]["returned"] == 1 and result["meta"]["partial"]
        assert "food-pantries/west-town" in result["meta"]["warning"]
        assert cli.request(args)["results"][0]["summary"] is None
        failure = cli.request(args + ["--match", "2600"])["error"]
        assert failure["code"] == 6 and "west-town" in failure["message"]
        fetch.return_value = category.replace(" West Town – Food &amp; Groceries", "")
        result = cli.request(args)
        assert result["meta"]["skipped_count"] == 1 and result["meta"]["page_total"] == 2
        miss = cli.request(args + ["--match", "absent"])
        assert miss["error"]["code"] == 6 and "west-town" in miss["error"]["message"]
        for link in ('<a rel=next href="/food-pantries/page/2/">Next</a>',
                     '<a href="?page=2">2</a>', '<link rel="alternate next" href="/more/">'):
            fetch.return_value = category.replace("</html>", link + "</html>")
            assert cli.request(args)["error"]["code"] == 6, link
        for broken in ("", category.replace("</article>", "", 1), category.replace("<h3>", "<b>"),
                       category.replace("</html>", ""), category.replace("<html>", '<html><a rel="next">')):
            fetch.return_value = broken
            failure = cli.request(args)
            assert failure["error"]["code"] == 6 and not failure["results"]
        dated = page.replace("membership", "membership&#xA;Date: 2026-04-04")
        assert cli.detail(dated, date(2026, 4, 4))["service_date"] == "2026-04-04"
        for broken in (page.replace("Who can come?", "Details"), page.replace("west-town", "east-town"),
                       dated.replace("2026-04-04", "2000-01-01"), dated.replace("04-04", "15-05")):
            fetch.return_value = broken
            assert cli.request(lookup)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        error = cli.request(args)["error"]
        assert error["code"] == 4 and error["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(args)["error"]["code"] == 5
        fetch.side_effect.status = 404
        assert cli.request(lookup)["error"]["code"] == 2


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_empty():
    import io
    from contextlib import redirect_stdout

    page = (FIXTURES / "category.html").read_text()
    grid = '<div class="grid max-w-2xl grid-cols-1 gap-x-8 gap-y-8 lg:mx-0 lg:max-w-none sm:grid-cols-2"></div>'
    empty = page.split("<article")[0] + grid + "</html>"
    for bad in (empty.replace(grid, grid + grid), empty.replace(grid, grid + "<article>"),
                empty.replace("<html>", "<html>Service unavailable"),
                empty.replace("<html>", "<html>Maintenance"), page.replace("article", "aside"),
                empty.replace("</div>", "Unavailable</div>")):
        with patch.object(cli, "fetch", return_value=bad):
            assert cli.request(["list", "food-pantries"])["error"]["code"] == 6
    for flags in ([], ["--json"]):
        with patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["list", "food-pantries", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["partial"]
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    url = cli.ROOT + "food-pantries/"
    page = (FIXTURES / "category.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        canonical = url.replace(cli.HOST, cli.HOST + ":443").rstrip("/") + "/#top"
        fetch.return_value = (page.encode(), "text/html", canonical)
        assert cli.fetch(url) == page
        fetch.return_value = (page.encode(), "text/html", url.rstrip("/") + "/archive")
        assert cli.request(["list", "food-pantries"])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_cases()
    result["checks"].append("listings_cost_dates_and_failures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
