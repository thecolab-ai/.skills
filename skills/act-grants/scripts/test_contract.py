#!/usr/bin/env python3
"""Offline ACT directory checks."""
from contextlib import redirect_stdout
from datetime import date, datetime
from io import StringIO
from unittest.mock import patch
import json
from pathlib import Path

import cli
from smoke_test import PAGE, fixtures, invoke
from contract_test import audit_skill


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    assert invoke("--listed", "Opēn")["results"] == invoke("--listed", "open")["results"]
    grant, = invoke("--listed", "open", "--search", "māinstream community")["results"]
    assert grant["description"] == "Support for mainstream community or social groups."
    assert grant["program"] == "Disability Inclusion Grants"
    with patch.object(cli, "fetch_text", return_value=PAGE), patch.object(cli, "datetime", wraps=datetime) as clock, \
            redirect_stdout(StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main(["--search", "mainstream"]) == 0
    assert grant["description"] in out.getvalue()
    legacy = "\n".join(line for line in PAGE.splitlines() if '<div class="search-me">' not in line)
    older = invoke("--listed", "open", page=legacy)
    assert len(older["results"]) == 2 and older["results"][0]["description"] is None
    assert older["results"][0]["benefit"] == grant["benefit"]
    assert older["meta"]["partial"] and "description" in older["meta"]["note"]
    invoke("--search", "mainstream", page=legacy, code=6)
    split = PAGE.replace("Support for mainstream", "Support.</p><p>Funding for mainstream")
    assert invoke("--search", "Support. Funding", page=split)["results"][0]["program"] == grant["program"]
    scholarship, = invoke("--search", "tuition fees")["results"]
    assert scholarship["benefit"] == "Funding for tuition fees."
    invoke("--listed", "closed", "--search", "tuition fees", code=2)
    broken = PAGE.replace('class="search-me"', 'class="unknown"', 1)
    assert invoke(page=broken)["meta"]["skipped"] == [{"position": 1, "program": grant["program"]}]
    invoke("--search", "mainstream", page=broken, code=6)
    invoke(page=PAGE.replace('class="search-me"', 'class="unknown"'), code=6)
    missing = PAGE.replace("Disability Inclusion Grants", "")
    assert invoke(page=missing)["meta"]["skipped"][0]["program"] == grant["title"]
    assert invoke("--search", "community group")["meta"]["returned"] == 2
    assert invoke("--search", "workforce")["meta"]["returned"] == 1
    assert "90 days" in invoke()["meta"]["note"]
    for args in (["--search", "  "], ["--search", "missing"], ["--listed", "upcoming"],
                 ["--page", "2"], ["--listed", "closed", "--search", "workforce"]):
        invoke(*args, code=2)
    for page in ("", '<a rel = "next" href="?page=2">More</a>' + PAGE, PAGE[:-15],
                 PAGE.replace("</html>", '<a rel="next">Next</a></html>'),
                 PAGE.replace("10 September", "11 September"), PAGE.replace("act-search-result result", "box", 1)):
        invoke(page=page, code=6)
    invoke(today=date(2026, 1, 1), code=6)
    boundary = '<div class="act-search-result result"'
    before, first, rest = PAGE.split(boundary, 2)
    duplicate = boundary.join([before, first, first, rest])
    m = invoke(page=duplicate)["meta"]
    assert m["partial"] and m["total"] == 5 and m["returned"] == 3 and m["skipped_count"] == 2
    assert [s["position"] for s in m["skipped"]] == [1, 2]
    invoke("--search", "Disability", page=duplicate, code=6)
    for page in (PAGE.replace(boundary, boundary + ' style="visibility: hidden"', 1),
                 PAGE.replace(boundary, boundary + ' style="visibility:hidden!important"', 1),
                 PAGE.replace("act-search-result__title", "title", 1),
                 PAGE.replace("funding-amount", "other", 1), PAGE.replace(">Open<", ">Unclear<", 1),
                 PAGE.replace("$15,000", "<del>$15,000</del>"), PAGE.replace("Who can apply:", "Contact:", 1)):
        m = invoke(page=page)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 3
        assert m["skipped"][0]["program"] == "Disability Inclusion Grants"
        invoke("--search", "Disability", page=page, code=6)
    invoke(page=cli.nzfetch.Blocked("403"), code=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="9"), code=4)
    assert limited["error"]["retry_after"] == "9"
    print(json.dumps(report))


def check_redirects():
    url = cli.URL
    canonical = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", canonical)) as response:
        assert cli.fetch_text(url) == "page"
        response.return_value = (b"page", "text/html", url.removesuffix("/") + "/maintenance")
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a different page")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    main()
