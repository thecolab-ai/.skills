#!/usr/bin/env python3
"""Check index identity, artist metadata and failures without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
INDEX = "".join(f"<a id='jump-{c}'></a>" for c in "#ABCDEFGHIJKLMNOPQRSTUVWXYZ")
INDEX += (FIXTURES / "index.html").read_text(encoding="utf-8")
PROFILE = (FIXTURES / "profile.html").read_text(encoding="utf-8")


def invoke(code, response, *args):
    url = cli.INDEX if args[0] == "search" else cli.ROOT + "/profile/split-enz"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "text/html", url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    else:
        assert data["meta"]["source_url"] == url
    return data


def check_fixture():
    data = invoke(0, INDEX, "search", "chills", "--kind", "profile")
    assert data["meta"]["unique_pages"] == 5 and data["meta"]["index_links"] == 6
    row, = data["results"]
    assert row["names"] == ["Chills, The", "The Chills"]
    assert len(invoke(0, INDEX, "search", "Flying Nun")["results"]) == 2
    assert "%C4%81" in invoke(0, INDEX, "search", "tairawhiti")["results"][0]["url"]
    record, = invoke(0, PROFILE, "profile", "split-enz")["results"]
    assert record["published"] == "2013-04-16" and record["updated"] is None
    assert record["alias_label"] == "aka Split Ends" and record["members"] is None
    assert record["labels"] == ["Mushroom Records", "White Cloud"]
    revised = PROFILE.replace("16 Apr 2013", "<span>Published: 16 Apr 2013</span> Updated: 4 Feb 2020")
    assert invoke(0, revised, "profile", "split-enz")["meta"]["latest_data"] == "2020-02-04"
    invoke(6, revised.replace("2020", "2010"), "profile", "split-enz")


def check_partial():
    hidden = INDEX.replace('<a class', '<!--<a class', 1).replace('The</a>', 'The</a>-->', 1)
    assert invoke(0, hidden, "search", "chills")["results"][0]["names"] == ["The Chills"]
    for bad in (INDEX.replace('data-name=', 'data-other=', 1),
                INDEX.replace('Chills, The</a>', 'Chills, The'),
                INDEX.replace('href="/profile/the-chills"', 'href="/profile/wrong"', 1)):
        data = invoke(0, bad, "search", "chills")
        assert data["results"][0]["names"] == ["The Chills"]
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["position"] == 1
        assert data["meta"]["skipped"][0]["name"] in ("the-chills", "Chills, The")
        invoke(6, bad, "search", "unknown")
    wrong = INDEX.replace('/labels/flying-nun', '/labels/other')
    assert invoke(0, wrong, "search", "chills")["meta"]["skipped"][0]["name"] == "Flying Nun"
    invoke(6, wrong, "search", "Flying Nun", "--kind", "labels")
    invoke(6, INDEX.replace('data-klass="Label"', 'data-klass="Unknown"'), "search", "chills")
    page = PROFILE.replace("body fact", "changed", 1)
    data = invoke(0, page, "profile", "split-enz")
    assert data["meta"]["skipped_count"] == 1 and data["meta"]["partial"]
    assert data["meta"]["skipped"][0]["name"] == "Mushroom Records"
    row, = data["results"]
    assert row["labels"] == ["White Cloud"]
    assert row["credit_links"] == [dict(box="labels", credit="White Cloud", url=cli.ROOT + "/labels/white-cloud")]
    external = PROFILE.replace(cli.ROOT + "/labels/", "https://example.org/labels/")
    assert invoke(0, external, "profile", "split-enz")["results"][0]["credit_links"] == []
    relative = PROFILE.replace(f'href="{cli.ROOT}/labels/white-cloud"', "class='link' href='/labels/white-cloud'")
    assert invoke(0, relative, "profile", "split-enz")["results"][0]["credit_links"] == row["credit_links"]
    member = PROFILE.replace("labels", "members").replace("Labels:", "Members:").replace("/members/", "/profile/")
    assert invoke(0, member, "profile", "split-enz")["results"][0]["credit_links"][0]["box"] == "members"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.ROOT + "/profile/split-enz")), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["profile", "split-enz"]) == 0
    assert "Skipped 1" in out.getvalue() and "/labels/white-cloud" in out.getvalue()


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_partial()
    for query in ("", "unknown"):
        invoke(2, INDEX, "search", query)
    invoke(2, PROFILE, "profile", "../other")
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    invoke(2, missing, "profile", "unknown")
    invoke(6, missing, "search", "chills")
    missing.asked_to_wait = True
    invoke(5, missing, "profile", "unknown")
    invoke(6, PROFILE, "profile", "another")
    invoke(6, "", "search", "chills")
    for old, new in (("jump-Z", "Z"), ("data-name", "data-new"), ("/profile/", "//invalid/"),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        invoke(6, INDEX.replace(old, new), "search", "chills")
    for old, new in (("2013", "2099"), ("author-date", "date-new"), ("body fact", "moved")):
        invoke(6, PROFILE.replace(old, new), "profile", "split-enz")
    for extra in ('<link rel = "alternate NEXT" href="?p=2"></html>', '<a rel=next href="?p=2"></a></html>',
                  '<a href="?page=2">Next</a></html>'):
        invoke(6, INDEX.replace("</html>", extra), "search", "Chills")
    invoke(4, cli.nzfetch.Blocked("403"), "search", "a")
    invoke(5, cli.nzfetch.FetchError("unavailable"), "search", "a")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "search", "a")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] alternate names, link types, publication and revision dates, failures")
    return 0


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    raise SystemExit(main())
