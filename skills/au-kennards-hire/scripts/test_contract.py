#!/usr/bin/env python3
"""Offline Kennards directory checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import LINKS, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch", return_value=PAGE) as fetch:
        for args in (["hours", "../x"], ["search", ""], ["hours", "albury", "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("hours", "another")[0] == 6
        for key in ("</html>", "Sunday", "NSW", "7:00AM", "25 December", "workingHours", "20261225", "postcode"):
            fetch.return_value = PAGE.replace(key, "changed")
            assert run("hours", "albury")[0] == 6, key
        fetch.return_value = PAGE.replace("</strong>\n<script", "</strong> (26 December 2026)\n<script")
        assert run("hours", "albury")[0] == 6
        fetch.return_value = PAGE.replace('"date": ""', '"date": "00010101T000000Z"')
        assert run("hours", "albury")[0] == 0
        fetch.return_value = PAGE.replace('20261225', '20211225').replace('December 2026', 'December 2021')
        code, doc = run("hours", "albury")
        assert not code and "past" in doc["meta"]["note"]
        fetch.return_value = (PAGE.replace("67 Union Road", "  ").replace("NORTH ALBURY", "")
                              .replace("NSW", "").replace("2640", ""))
        code, doc = run("hours", "albury")
        assert not code and doc["meta"]["partial"] and doc["results"][0]["address"] is None
        assert doc["results"][0]["weekly"]["Sunday"] == "Closed"
        directory = {"context": {"routeParams": {}}, "route": {"name": "branch"}}
        data = json.dumps({"props": {"pageProps": {"layoutData": {"sitecore": directory}}}})
        fetch.return_value = ('<html><h1>Find a Branch</h1><script id="__NEXT_DATA__" '
                              'type="application/json">' + data + '</script></html>')
        assert run("hours", "not-a-branch")[0] == 2
        fetch.return_value = PAGE.replace("branchValue", "changed")
        assert run("hours", "albury")[0] == 6
        fetch.return_value = ""
        assert run("hours", "albury")[0] == 6
        fetch.return_value = LINKS
        assert run("search", "unknown")[0] == 2
        for key in ("</urlset>", "/branch/", "<loc>"):
            fetch.return_value = LINKS.replace(key, "")
            assert run("search", "Albury")[0] == 6, key
        fetch.side_effect = cli.nzfetch.FetchError("unknown")
        fetch.side_effect.status = 404
        assert run("hours", "albury")[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("hours", "albury")
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("hours", "albury")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("hours", "albury")[0] == 5


def check_redirects():
    directory = {"context": {"routeParams": {}}, "route": {"name": "branch"}}
    payload = json.dumps({"props": {"pageProps": {"layoutData": {"sitecore": directory}}}})
    page = ('<html><h1>Find a Branch</h1><script id="__NEXT_DATA__" '
            'type="application/json">' + payload + '</script></html>').encode()
    fallback = cli.STORES.rstrip("/")
    for target, body, expected in ((fallback, page, 2), (fallback, page.replace(b"Find a Branch", b"Error"), 6),
                                   (cli.ROOT, page, 6), (cli.STORES + "other", page, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", target)):
            assert run("hours", "not-a-branch")[0] == expected
    with patch.object(cli, "fetch", return_value=LINKS):
        for query in ("Ālbury", "A\u0304lbury"):
            assert run("search", query)[0] == 0
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(LINKS.encode(), "", cli.INDEX + "/")):
        assert run("search", "Albury")[0] == 0
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(LINKS.encode(), "", cli.ROOT)):
        assert run("search", "Albury")[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", cli.STORES.rstrip("/"))):
        assert run("hours", "albury")[0] == 6


def check_answers():
    from contextlib import redirect_stdout
    from io import StringIO

    with patch.object(cli, "fetch", return_value=PAGE.replace("7:00AM", "unknown", 1)):
        code, doc = run("hours", "albury")
        assert not code and doc["meta"]["partial"] and doc["meta"]["skipped"] == ["Monday"]
        weekly = doc["results"][0]["weekly"]
        assert weekly["Monday"] is None and weekly["Tuesday"] == "7:00AM - 5:00PM"
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["hours", "albury"]) == 0
        assert "Monday Unknown" in out.getvalue() and "Skipped 1" in out.getvalue()
    with patch.object(cli, "fetch", return_value=LINKS.replace("access-sydney", "lift-and-shift-belmont")):
        assert run("search", "Lift & Shift")[1]["results"][0]["slug"] == "lift-and-shift-belmont"
    extra = ('<url><loc>' + cli.STORES + 'st-marys</loc></url>'
             '<url><loc>' + cli.STORES + 'broken/link</loc></url><url/>')
    with patch.object(cli, "fetch", return_value=LINKS.replace("</urlset>", extra + "</urlset>")):
        for query, slug in (("“Āccess–Sydney”", "access-sydney"), ("Sydney Access", "access-sydney"),
                            ("St. Mary’s", "st-marys")):
            code, doc = run("search", query)
            assert code == 0 and doc["results"][0]["slug"] == slug
            assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 2
            assert doc["meta"]["skipped"] == ["broken/link", "Sitemap entry 6"]
        assert run("search", "broken")[0] == 6
    page = PAGE.replace("<html>", "<html>Phone (02) 5550 0000 ").replace(
        '"name": "ALBURY"', '"name": "ALBURY", "phone": "(02) 5550 0000"')
    with patch.object(cli, "fetch", return_value=page) as fetch:
        assert run("hours", "albury")[1]["results"][0]["phone"] == "(02) 5550 0000"
        fetch.return_value = page.replace("5550", "5551", 1)
        assert run("hours", "albury")[1]["results"][0]["phone"] is None
        for wrapper in ("<span hidden>{}</span>", "<del>{}</del>", "<template>{}</template>"):
            fetch.return_value = page.replace("Phone (02) 5550 0000", wrapper.format("Phone (02) 5550 0000"))
            assert run("hours", "albury")[1]["results"][0]["phone"] is None
        fetch.return_value = PAGE.replace("<span><strong>Sunday", "<span hidden><strong>Sunday")
        doc = run("hours", "albury")[1]
        assert doc["results"][0]["weekly"]["Sunday"] is None and doc["meta"]["skipped"] == ["Sunday"]


if __name__ == "__main__":
    check_answers()
    check_redirects()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["links", "opening times", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
