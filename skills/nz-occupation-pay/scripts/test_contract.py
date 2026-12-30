#!/usr/bin/env python3
"""Offline verification of category identity, counts and estimate coverage."""
from pathlib import Path
from unittest.mock import patch
import json
import subprocess
import sys

import cli
from smoke_test import PAGE, fixtures
from contract_test import run_contract_test


def tests():
    fixtures()
    failed = subprocess.run([sys.executable, cli.__file__, "--bad", "--json"],
                            timeout=5, capture_output=True)
    assert failed.returncode == 2 and json.loads(failed.stdout)["error"]["code"] == 2
    for args in (["pay", "../x"], ["pay", "106-electrical", "--find", " "], ["bad"]):
        assert cli.run(args)["error"]["code"] == 2
    item = dict(code="106", nameEnglish="Electrical", url=cli.INDEX + "/106-electrical")
    group = dict(minorClassifications=[item])
    props = dict(tecApiData=dict(majorWorkCategories=[group, group]), pageData=dict(publishDate="09 Oct 2026"),
                 key="work/explore-career-ideas")
    directory = (f'<a href="{item["url"]}">Electrical</a><script id="__NEXT_DATA__">' +
                 json.dumps(dict(props=dict(pageProps=props))) + '</script></html>')
    with patch.object(cli, "read_page", return_value=directory):
        row, = cli.run(["categories", "--json"])["results"]
        assert row["slug"] == "106-electrical"

    group["minorClassifications"].append(dict(code="107", url=cli.INDEX + "/107-infrastructure"))
    damaged = (f'<a href="{item["url"]}">Electrical</a><a href="{cli.INDEX}/107-infrastructure">Other</a>'
               '<script id="__NEXT_DATA__">' + json.dumps(dict(props=dict(pageProps=props))) + '</script></html>')
    partial = cli.parse(damaged, cli.INDEX)
    assert partial["results"] == [row] and partial["meta"]["skipped_count"] == 1
    assert partial["meta"]["skipped"][0]["title"] == "107"
    no_code = damaged.replace('"code": "107", ', '')
    assert cli.parse(no_code, cli.INDEX)["meta"]["skipped"] == partial["meta"]["skipped"]
    with patch.object(cli, "read_page", return_value=damaged.replace('107-infrastructure">Other', '108-other">Other')):
        assert cli.run(["categories"])["error"]["code"] == 6
    # A damaged category cannot account for another link with the same numeric prefix.
    for wrong in (damaged.replace('107-infrastructure">Other', '107-other">Other'),
                  damaged.replace('107-infrastructure', '106-other')):
        with patch.object(cli, "read_page", return_value=wrong):
            assert cli.run(["categories"])["error"]["code"] == 6

    def run(page, *args):
        with patch.object(cli, "read_page", return_value=page):
            return cli.run(["pay", "106-electrical", "--json", *args])

    assert run(PAGE, "--find", "Kāimahi hīko")["results"][0]["title"] == "Electrician"
    from smoke_test import SAMPLE
    data = json.loads(SAMPLE)
    lift, job = data["props"]["pageProps"]["tecApiData"]["occupations"]
    lift["alternateTitles"] = [{"content": "Electrician"}]
    job.update(titlePluralEnglish="Electricians", alternateTitles=[None, {"content": "Electrical fitter, Sparky"}])
    job["remunerations"] += [None, dict(frequency="Hourly", midLowerBound=31.73, midUpperBound=51.44),
                             dict(frequency="Weekly", midLowerBound=1269, midUpperBound=2057)]
    page = PAGE.replace(SAMPLE, json.dumps(data))
    for term in ("electricians", "Sparky", "‘Electrical–fitter’", "Electrician"):
        found, = run(page, "--find", term)["results"]
        assert found["title"] == "Electrician" and found["most_common_low_nzd"] == 66000
        assert found["hourly"] == dict(most_common_low_nzd=31.73, most_common_high_nzd=51.44)
        assert found["weekly"] == dict(most_common_low_nzd=1269, most_common_high_nzd=2057)
        assert ("matched_alternate_title" in found) == ("electrician" not in term.lower())
    assert run(page.replace("31.73", "100"), "--find", "Sparky")["results"][0]["hourly"] is None
    assert run(page.replace("66000", "null"), "--find", "electrician")["error"]["code"] == 6
    assert run(PAGE)["results"][0]["weekly"] is None
    missing = cli.nzfetch.FetchError("404 after wait")
    missing.status, missing.asked_to_wait = 404, True
    with patch.object(cli, "read_page", side_effect=missing):
        assert cli.run(["pay", "106-electrical"])["error"]["code"] != 2
    miss = run(PAGE, "--find", "notarealoccupationzzz")
    assert miss.get("error", {}).get("code") == 2 and not miss["meta"]["partial"]
    unknown = run(PAGE.replace("66000", "null"), "--find", "electrician")
    assert unknown["error"]["code"] == 6 and unknown["meta"]["partial"]
    assert unknown["meta"]["skipped"][0]["title"] == "Electrician"
    assert run(PAGE.replace("Yearly", "Weekly"))["meta"]["skipped_count"] == 2
    alternate = run(PAGE.replace("T00750", "K00008"))
    assert not alternate["meta"]["partial"]
    assert any(r["code"] == "K00008" for r in alternate["results"])
    for new in ("0", "null", "-1", "120001", '"unknown"'):
        data = run(PAGE.replace("66000", new))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["title"] == "Electrician"
        assert data["results"][0]["title"] == "Lift technician"
    for broken in ("", PAGE[:-8], PAGE.replace("of 2", "of 3"), PAGE.replace("Yearly", "Weekly"),
                   PAGE.replace("09 Oct 2026", "09 Oct 2099"), PAGE.replace("106-electrical", "123-other"),
                   PAGE.replace("</html>", '<a rel="next"></a></html>')):
        assert run(broken)["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli, "read_page", side_effect=exc):
            failure = cli.run(["categories"])
            assert failure["error"]["code"] == code and not failure["results"]
            if exc.retry_after:
                assert failure["error"]["retry_after"] == "15"


def check_empty_results():
    from smoke_test import SAMPLE
    source = json.loads(SAMPLE)
    props = source["props"]["pageProps"]
    props["tecApiData"]["occupations"] = []
    empty = PAGE.replace(SAMPLE, json.dumps(source)).replace("1-2 of 2", "0-0 of 0")
    with patch.object(cli, "read_page", return_value=empty):
        data = cli.run(["pay", "106-electrical"])
        assert "error" not in data and data["results"] == []
        assert "No occupations listed" in data["meta"]["warning"]
    for bad in (empty.replace("Showing career ideas 0-0 of 0", ""), empty.replace("0-0", "1-0"),
                PAGE.replace("1-2", "0-0"), PAGE.replace("1-2", "1-0"),
                empty.replace("of 0", "of 2"), empty.replace("0-0", "1-2"),
                empty.replace("occupations", "other"), empty.replace("</html>", "Unavailable</html>"),
                empty.replace("</html>", "<a rel='next'></a></html>"),
                empty.replace("</html>", f"<a href='{cli.INDEX}/occupation/T00750-job'></a></html>")):
        with patch.object(cli, "read_page", return_value=bad):
            assert cli.run(["pay", "106-electrical"])["error"]["code"] == 6
    for target, code in ((cli.INDEX, 6), (cli.INDEX + "/106-electrical/", 0)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", target)):
            data = cli.run(["pay", "106-electrical"])
            assert data.get("error", {}).get("code", 0) == code
    props["tecApiData"] = {"majorWorkCategories": []}
    props["key"] = "work/explore-career-ideas"
    directory = PAGE.replace(SAMPLE, json.dumps(source)).replace("Showing career ideas 1-2 of 2", "")
    with patch.object(cli, "read_page", return_value=directory):
        assert cli.run(["categories"])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty_results()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    tests()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
