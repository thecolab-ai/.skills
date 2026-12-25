#!/usr/bin/env python3
"""Check directory, branch selection, inconsistent hours and errors offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixture
from contract_test import run_contract_test

NS = "urn:fixture/schemas/sitemap/0.9"
MAP = f"""<sitemapindex xmlns="{NS}"><sitemap><loc>{cli.ROOT}/sitemap_pages_1.xml?from=1&amp;to=2</loc></sitemap></sitemapindex>"""
LIST = f"""<urlset xmlns="{NS}">
<url><loc>{cli.PREFIX}branch-example</loc><lastmod>2026-10-11T17:26:24+11:00</lastmod></url>
<url><loc>{cli.PREFIX}other</loc><lastmod>2025-09-05T16:36:56+10:00</lastmod></url></urlset>"""
BRANCH = ["branch", "branch-example"]


def run(args, code, sources):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=sources), patch.object(cli, "MIN_PAGES", 2), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT + "/") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    result = run(["find", "Branch Example"], 0, [MAP, LIST])
    assert result["meta"]["partial"] and result["meta"]["returned"] == 1 and result["meta"]["total"] == 2
    data = run(BRANCH, 0, [MAP, LIST, PAGE])
    assert data["meta"]["latest_data"] == data["results"][0]["page_modified"]
    mobile = PAGE.replace("Example Centre, QLD 4000, AU", "NZ").replace('country="AU"', 'country="NZ"')
    assert run(BRANCH, 0, [MAP, LIST, mobile])["results"][0]["address"] is None
    for cmd in ("branch", "find"):
        run([cmd, "absent"], 2, [MAP, LIST])
        run([cmd, "../bad"], 2, [])
    run(BRANCH + ["--page", "2"], 2, [])
    run(BRANCH, 2, [MAP, LIST, PAGE.replace('country="AU"', 'country="SG"')])
    for bad in ("", MAP.replace("_1.", "_2."), MAP.replace("</sitemapindex>", MAP + "</sitemapindex>")):
        run(BRANCH, 6, [bad])
    for bad in (LIST[:-10], LIST.replace("other", "branch-example"), LIST.replace("2026", "2099")):
        run(BRANCH, 6, [MAP, bad])
    for bad in ("", PAGE[:-10], PAGE.replace("07:00", "09:00", 1), PAGE.replace("FRIDAY", "MONDAY"),
                PAGE.replace("07:00", "26:00"), PAGE.replace("sl-cats", "changed"), PAGE.replace("sl-name", "changed"),
                PAGE.replace("branch-example", "other"), PAGE.replace("</html>", '<link rel="next" href="?page=2"></html>'),
                PAGE.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')):
        run(BRANCH, 6, [MAP, LIST, bad])
    run(BRANCH, 5, [cli.nzfetch.FetchError("timeout")])
    run(BRANCH, 4, [MAP, cli.nzfetch.Blocked("403")])
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run(BRANCH, 4, [MAP, LIST, limited])["error"]["retry_after"] == "20"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
