#!/usr/bin/env python3
"""Verify service boundaries, date precision and incomplete schedules offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    learning = PAGE.replace(">Chef<", ">Learning and Development Officer<")
    for fragment in ("Learning an", "Learning & Development", "nd Development"):
        assert sample("--role", fragment, page=learning)["meta"]["returned"] == 1
    page = PAGE.replace(">Chef<", ">Safety &amp; Surface Technician<")
    filtered = sample("--role", "Sāfety–and Surface", page=page)
    assert filtered["results"][0]["roles"][0]["title"] == "Safety & Surface Technician"
    assert filtered["meta"]["courses_without_listed_roles"] == ["Junior Officer Common Training 27-2"]
    assert "Junior Officer Common Training 27-2" in filtered["meta"]["notice"]
    assert "27-2" in sample("--role", "missing")["meta"]["notice"]
    damaged = sample(page=PAGE.replace(">Chef<", ">Ch\ufffdf<"))
    assert len(damaged["results"]) == 3 and damaged["meta"]["skipped_count"] == 1
    assert "role 1" in damaged["meta"]["skipped"][0]
    assert [r["title"] for r in damaged["results"][0]["roles"]] == ["Combat System Specialist"]
    for label in ("Basic Common", "suitability"):
        damaged = sample(page=PAGE.replace(label, "\ufffd"))
        assert len(damaged["results"]) == 2 and damaged["meta"]["skipped_count"] == 1
    assert sample(page=PAGE.replace("Roles and dates", "Roles \ufffd dates"))["error"]["code"] == 6
    for argv in (["space"], ["army", "--role", " "], ["army", "--page", "2"]):
        with patch.object(cli, "read_source") as get, redirect_stdout(io.StringIO()) as out:
            assert cli.main(argv + ["--json"]) == 2
            get.assert_not_called()
            assert json.loads(out.getvalue())["error"]["code"] == 2
    for page in ("", PAGE[:-10], PAGE.replace("Applications open", "Applications closed"),
                 PAGE.replace("applications have closed", "check status"), PAGE.replace("/navy/", "/army/"),
                 PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        assert sample(page=page)["error"]["code"] == 6
    hidden = PAGE.replace("<main>", "<!--<main>").replace("</main>", "</main>-->")
    assert sample(page=hidden).get("error", {}).get("code") == 6
    assert sample(day="2028-01-01")["error"]["code"] == 6
    assert sample(day="2027-02-01")["meta"]["skipped_count"] == 1
    assert sample(page=PAGE.replace("Aug", "Sept"))["results"][0]["course_start"] == "2027-09-23"
    for old, new in (("23 Aug", "32 Aug"), ("11 Dec", "11 Jan"), ("May '26 - Jan", "May '28 - Jan"),
                     ("Closing Soon", "Cancelled"), ('data-intakeid="132"', 'data-intakeid=""')):
        broken = PAGE.replace(old, new, 1)
        result = sample(page=broken)
        assert result["meta"]["partial"] and result["meta"]["returned"] == 2
        assert "Basic Common Training" in result["meta"]["skipped"][0]
        assert sample("--role", "Chef", page=broken)["error"]["code"] == 6
    broken = PAGE.replace("browse-roles/chef", "other/chef")
    result = sample(page=broken)
    assert len(result["results"][0]["roles"]) == 1 and "Chef" in result["meta"]["skipped"][0]
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4)):
        with patch.object(cli, "read_source", side_effect=exc):
            data = cli.lookup(["navy"])
            assert data["error"]["code"] == code and not data["results"]
            if exc.retry_after:
                assert data["error"]["retry_after"] == "15"


def check_empty():
    import re
    pattern = r'(<div class="table-body">).*?(\n        </div>)'
    empty = re.sub(pattern, r"\1\2", PAGE, flags=re.S)
    assert sample(page=empty)["error"]["code"] == 6
    partial = re.sub(pattern, r"\1\2", PAGE, count=1, flags=re.S)
    one = sample(page=partial)
    assert one["results"] and one["meta"]["partial"]
    assert "Currently Recruiting" in one["meta"]["skipped"][0]
    assert sample("--role", "Chef", page=partial)["error"]["code"] == 6
    assert sample(page=empty.replace('class="table-body">', 'class="table-body">Error'))["error"]["code"] == 6


def check_redirects():
    for final, code in ((cli.source("navy") + "/", 0), (cli.source("army"), 6)):
        reply = PAGE.replace(cli.source("navy"), final) if not code else PAGE
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(reply.encode(), "text/html", final)):
            assert cli.lookup(["navy"], "2026-12-24").get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    tests()
    raise SystemExit(run_contract_test(ROOT))
