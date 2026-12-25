#!/usr/bin/env python3
"""Exercise sitemap and advertised details."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def reply(text, url=cli.SHOW + "cirque-empire"):
    return text.encode("utf-8"), "text/html", url


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/show.html").read_text()
    index = f'<sitemapindex xmlns="urn:sitemap"><sitemap><loc>{cli.MAP}</loc></sitemap></sitemapindex>'
    urls = f'<urlset xmlns="urn:sitemap"><url><loc>{cli.SHOW}cirque-empire</loc></url></urlset>'
    query = ["--show", "cirque-empire"]
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        assert run("--show", "../")[0] == run("--search", " ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = reply(sample)
        code, data = run(*query)
        assert code == 0 and data["meta"]["performances_listed"] == 1
        row, = data["results"]
        assert row["location_label"] == "The Civic" and row["price_label"] == "$55.00 - $129.00"
        assert row["performances"][0]["start"] == "2027-03-11T19:00:00+13:00"
        redirected_url = cli.SHOW + "nzmm24-fromthepit"
        redirected_html = sample.replace("cirque-empire", "nzmm24-fromthepit").replace(
            "11 Mar - 21 Mar 2027", '<span class="past-label">Past Event</span>12 Nov 2016')
        fetch.return_value = reply(redirected_html, redirected_url)
        code, data = run("--show", "fromthepit-2023-music-photography-exhibition")
        assert code == 6 and not data["results"], "another show answered"
        code, data = run("--show", "nzmm24-fromthepit")
        assert code == 0 and data["results"][0]["date_label"] == "Past Event 12 Nov 2016"
        fetch.return_value = reply(sample, cli.BASE)
        assert run(*query)[0] == 6
        fetch.return_value = reply(sample.replace("03-11T19:00:00+13", "04-04T17:00:00+12"))
        assert run(*query)[0] == 0
        fetch.return_value = reply(sample.split("<script")[0] + sample.split("</script>")[1])
        assert run(*query)[1]["results"][0]["performances"] is None
        for bad in ("", sample[:-9], sample.replace("</html>", '<a href="?p=2">Next</a></html>'), sample.replace("price", "cost"), sample.replace("+13", "+12"),
                    sample.replace("startDate", "date"), sample.replace("cirque-empire", "other", 1)):
            fetch.return_value = reply(bad)
            assert run(*query)[0] == 6
        fetch.side_effect = [reply(index, cli.INDEX), reply(urls, cli.MAP),
                             reply(index, cli.INDEX), reply(urls, cli.MAP)]
        assert run("--search", "Cirque Empire")[1]["results"][0]["slug"] == "cirque-empire"
        assert run("--search", "unknown")[0] == 2
        fetch.side_effect = [reply(index.replace("</sitemapindex>", "<sitemap/></sitemapindex>"), cli.INDEX),
                             reply(index, cli.INDEX), reply(urls[:-9], cli.MAP)]
        assert run("--search", "a")[0] == run("--search", "b")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run(*query)
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert run(*query)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*query)[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture times, sitemap, schema and errors")
    for mode, value in (("--search", "cirque"), ("--show", "nytc-joseph")):
        code, data = run(mode, value)
        if code in (4, 5):
            print("[SKIP]", data["error"]["message"])
            break
        if code:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
        assert data["meta"]["matches"] == len(data["results"]) > 0
        if mode == "--show":
            assert "Past Event" in data["results"][0]["date_label"]
        print("[PASS] live", mode, data["meta"]["matches"])
