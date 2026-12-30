#!/usr/bin/env python3
"""Check local filters, source mapping, paging and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture

ARGS = ["--region", "Otago"]


def invoke(code, args=ARGS, body=SAMPLE):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_text", side_effect=[body]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(0)["meta"]["paging_complete"]
    # A card can display a town outside the region picker's vocabulary.
    town = SAMPLE.replace(">Otago<", ">Christchurch<").replace('value="Otago"', 'value=""')
    assert invoke(0, [], town)["results"][0]["region"] == "Christchurch"
    invoke(6, [], town.replace("Christchurch", " "))
    second = SAMPLE.replace(">2<!--", ">26<!--").replace("</html>", '<a aria-current="page">2</a></html>')
    meta = invoke(0, ARGS + ["--page", "2"], second)["meta"]
    assert meta["pages"] == 2 and not meta["paging_complete"] and meta["next_page"] is None
    assert meta["source_url"].endswith("?region=Otago&page=2")
    invoke(6, body=second)
    first = second.replace('page">2', 'page">1').replace(">26<!--", ">3<!--")
    link = '<a href="/opportunities?region=Otago&amp;page=2">2</a>'
    with patch.object(cli, "SIZE", 2):
        invoke(6, body=first)
        invoke(6, body=first.replace("</html>", link.replace("region=Otago&amp;", "") + "</html>"))
        assert invoke(0, body=first.replace("</html>", link + "</html>"))["meta"]["next_page"] == 2
        conflict = link + link.replace("Otago", "Auckland")
        invoke(6, body=first.replace("</html>", conflict + "</html>"))
    invoke(6, ARGS + ["--commitment", "regular"])
    for args in (["--region", "unknown"], ["--commitment", "any"], ARGS + ["--page", "2"], ["--page", "0"]):
        invoke(2, args)
    for old, new in ((">2<!--", ">3<!--"), ("other", "sample"),
                     ("Otago", "Tasman"),
                     ("/opportunities/", "//external/"), ("</html>", "")):
        invoke(6, body=SAMPLE.replace(old, new, 1))
    invoke(6, body=SAMPLE.replace("w-32", "width"))
    blank = SAMPLE.split("<a ")[0]
    for page in (SAMPLE.split("<p ")[0] + "<h2>No opportunities found</h2>", blank.replace(">2<!--", ">0<!--")):
        invoke(6, body=page + "</html>")
    invoke(6, body=SAMPLE.replace(">2<!--", ">0<!--"))
    invoke(6, body="")
    invoke(4, body=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


def check_roles():
    for arg, value in (("  HAWKE’S  BAY ", "Hawke&#x27;s Bay"), ("Manawatū–Whanganui", "Manawatu-Whanganui")):
        rows = invoke(0, ["--region", arg], SAMPLE.replace("Otago", value))["results"]
        assert [row["teams_welcome"] for row in rows] == [True, False]
    for old, new, slug in (("w-32", "width", "sample"), ('text-center">Regular', 'text-center">Other', "other"),
                           ("Example group", "&nbsp;", "sample")):
        data = invoke(0, body=SAMPLE.replace(old, new, 1))
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == ["/opportunities/" + slug]
        assert meta["returned"] == 1 and meta["total"] == 2
    with patch.object(cli, "fetch_text", return_value=SAMPLE.replace("Driver", " ")), redirect_stdout(io.StringIO()) as out:
        assert cli.main(ARGS) == 0
    assert "Skipped 1 /opportunities/other" in out.getvalue() and "Teams welcome" in out.getvalue()
    keyword = '<input type="search" value="Sort &amp; pack"/>'
    team = '<button aria-pressed="true"><svg><path/></svg>Team-friendly</button>'
    page = SAMPLE.split('<a href="/opportunities/other"')[0].replace(">2<!--", ">1<!--") + "</html>"
    page = page.replace("<html>", "<html>" + keyword + team)
    args = ARGS + ["--keyword", "Sort & pack", "--team-friendly"]
    assert invoke(0, args, page)["meta"]["source_url"].endswith("region=Otago&q=Sort+%26+pack&team=1")
    for bad in (page.replace(keyword, ""), page.replace("true", "false"), page.replace("Teams welcome", "")):
        invoke(6, args, bad)
    invoke(2, ["--keyword", " ’ "])
    # A broken title must not hide a contradictory badge or commitment.
    mixed = SAMPLE.replace("<html>", "<html>" + team).replace("Driver", "")
    invoke(6, ARGS + ["--team-friendly"], mixed)
    mixed = SAMPLE.replace('value=""', 'value="one-off"').replace("Driver", "")
    invoke(6, ARGS + ["--commitment", "one-off"], mixed)
    with patch.object(cli, "SIZE", 1):
        first = page.replace(">1<!--", ">2<!--").replace("</html>", '<a aria-current="page">1</a>'
                             '<a href="/opportunities?region=Otago&amp;q=Sort+%26+pack&amp;team=1&amp;page=2">2</a></html>')
        assert invoke(0, args, first)["meta"]["next_page"] == 2
        invoke(6, args, first.replace("team=1&amp;", ""))


def check_empty():
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    args = ["--region", "Gisborne", "--commitment", "one-off"]
    for term in ("maintenance qzzz", "unavailable", "load more", "?page=2"):
        echoed = empty.replace("<select ", f'<input type="search" value="{term}"/><select ', 1)
        assert invoke(0, args + ["--keyword", term], echoed)["meta"]["total"] == 0
        invoke(6, args + ["--keyword", term], echoed.replace("</html>", "<p>Under maintenance</p></html>"))
    assert invoke(0, ["--region", "Remote", "--commitment", "One‑Off"],
                  empty.replace("Gisborne", "Remote"))["meta"]["notice"].endswith("may list remote work.")
    final = cli.BASE + "/?commitment=one-off&region=Gisborne"
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "", final)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["total"] == 0
        assert "No roles listed" in out.getvalue()
    for bad in (cli.BASE, final.replace("Gisborne", "Otago"), final + "&region=Otago"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "", bad)):
            assert cli.run(args)["error"]["code"] == 6
    for extra in ("Unable to load", "<a rel='next' href='?page=2'>Next</a>", SAMPLE.split("</select>")[-1]):
        invoke(6, args, empty.replace("</html>", extra + "</html>"))
    for bad in (empty.replace("<h2 ", "<template><h2 ").replace("</p>", "</p></template>"),
                empty.replace("Try adjusting", "Unable to load"), empty.replace("No opportunities found", ""),
                empty.replace("<h2 ", "<!--<h2 ").replace("</h2>", "</h2>-->")):
        invoke(6, args, bad)


if __name__ == "__main__":
    check_roles()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
