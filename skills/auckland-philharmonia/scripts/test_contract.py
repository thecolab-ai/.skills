#!/usr/bin/env python3
"""Check calendar paging, dates, selection and incomplete sources offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(pages, expected, *args):
    with patch.object(cli.time, "sleep") as pause, patch.object(cli.nzfetch, "fetch_text", side_effect=pages) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert [c.args for c in pause.call_args_list] == [(10,)] * max(0, len(pages) - 1)
        assert fetch.call_count == len(pages)
        for i, call in enumerate(fetch.call_args_list, 1):
            assert call.args[0] == (cli.URL if i == 1 else f"{cli.URL}page/{i}/")
        return data


def checks():
    page = fixture()
    second = (page.replace("On - ", "On - Page 2 - ").replace("/example/", "/example-2/")
              .replace("2 Mar 2027", "7 Jul 2020").replace("Example Hall", "Other Park"))
    empty = page[:page.index('<div id=')] + '</div><span>Subscribe to our newsletter</span></html>'
    # A calendar without concerts looks the same as one that failed, so it is never "no concerts".
    check([empty], 6)
    third = empty.replace("On - ", "On - Page 3 - ")
    box = third[third.index("<div "):third.index("<span>")]
    for old, new in ((box, f"<!--{box}-->"), (box, f"<template>{box}</template>"), (box, f"<div hidden>{box}</div>"),
                     (box, f"<details>{box}</details>"), (box, box + "<style>.concert-list-container{display:none}</style>"),
                     (box, box + "<p>The search is still loading</p>"), (box, box + "<div hidden/>"),
                     (box, box + '<button data-href="?page=4">Next</button>'),
                     ("</div><span>", "<span>"), ("</div><span>", "Concerts unavailable</div><span>"),
                     ("</div><span>", "<div></div><span>"), ("</div><span>", "<!-- --></section></div><span>"),
                     ("</html>", "<a rel='next' href='/page/4/'>More</a></html>"),
                     ("</html>", '<a href="/page/4/"><span>Next</span></a></html>')):
        assert old in third
        check([page, second, third.replace(old, new)], 6)
    def advertised(number):
        return page.replace("</html>", f'<a href="/page/{number}/">{number}</a></html>')

    for label in ("Page 1 of 3", "Showing 1 of 3 performances"):
        check([page.replace("</html>", f"<p>{label}</p></html>"), second, third], 6)
    check([advertised(3), second, third], 6)
    check([advertised(2), second, third], 0)
    check([page, second.replace("</html>", '<a rel="next" href="?page=3">Next</a></html>'), third], 6)
    pages = [page, second, third]
    # Every page counts, not only the last.
    failed = "<p>Unable to load more events.</p></html>"
    check([page.replace("</html>", failed)], 6)
    check([page, second.replace("</html>", failed)], 6)
    # A full page and then a blank one does not prove that the calendar ended there.
    start, stop = page.index("<div id="), page.index("</div><span>")
    card = page[start:stop]
    full = page[:start] + "".join(card.replace("/example/", f"/example-{n}/").replace("song", f"song {n}")
                                  for n in range(cli.SIZE)) + page[stop:]
    after = empty.replace("On - ", "On - Page 2 - ")
    meta = check([full, after], 0)["meta"]
    assert meta["listed"] == 20 and not meta["paging_complete"] and "may be missing" in meta["warnings"][1]
    check([full, after], 6, "Absent")
    check([], 2, " ")
    check([], 2, "--month", "2027-13")
    check([], 2, "--unknown")
    check(pages, 2, "Absent")
    check(pages, 2, "--month", "2024-12")
    for query in ("hikoi", "series"):
        meta = check(pages, 0, query)["meta"]
        assert meta["listed"] == meta["total"] == meta["pages"] == 2 and meta["paging_complete"]
        assert meta["latest_data"] is None and "Past start" in meta["warnings"][-1]
    row, = check(pages, 0, "park", "--month", "2020-07")["results"]
    assert row["page"] == 2 and row["start"] == "2020-07-07T18:30+12:00"
    for bad in ("", page[:-20], page + page, page.replace("2 Mar", "31 Feb"),
                page.replace("Tue", "Wed"), page.replace("/example/", "/../test/"),
                page.replace("concert-label", "category"), page.replace("Example Hall", ""),
                page.replace("concert-venue", "venue"), page.replace("concert-title", "name"),
                page.replace("concert-list-item", "other"), page.replace("Example Hall", "Cancelled")):
        check([bad], 6)
    for bad in (page, "", second.replace("/example-2/", "/example/"), second.replace("18:30", "TBC")):
        check([page, bad], 6)
    check([cli.nzfetch.Blocked("403")], 4)
    check([page, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check([page, limited], 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["dates", "repeated titles", "pagination", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
