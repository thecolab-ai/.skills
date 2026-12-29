#!/usr/bin/env python3
"""Check news card dates and page boundaries."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = F["grid"] + F["card"] + "</div></main></html>"


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", url)
        result = cli.main(["ontour", *args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "--query", "rhythm alps")
    assert data["meta"]["pages"] == 382 and data["meta"]["next_page"] == 2
    assert data["meta"]["total"] is None and not data["meta"]["paging_complete"]
    row, = data["results"]
    assert row["published"] == "2026-12-21" and row["headline"].startswith("Rhythm & Alps")
    assert row["url"].endswith("/rhythm-alps-unveils-2026-festival-timetable/")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    last = (PAGE.replace('ontour/">', 'ontour/page/2/">').replace('rel="next"', 'rel="prev"')
            .replace('prev" href="https://www.muzic.nz/news-category/ontour/page/2/"',
                     'prev" href="https://www.muzic.nz/news-category/ontour/"')
            .replace('data-page="1" data-max-pages="382" data-start="1" data-end="1"',
                     'data-page="2" data-max-pages="2" data-start="25" data-end="25"')
            .replace("December 2026", "December 2003"))
    extra = '<link rel="next" href="https://www.muzic.nz/news-category/ontour/page/3/">'
    for page in (last, extra + last):
        meta = invoke(0, page, "--page", "2")["meta"]
        assert meta["next_page"] is None and meta["total"] == 25 and "Historical" in meta["warning"]
    empty = PAGE.replace(F["card"], "").replace('data-max-pages="382" data-start="1" data-end="1"',
                                               'data-max-pages="0" data-start="0" data-end="0"')
    empty = empty.replace('<link rel="next" href="https://www.muzic.nz/news-category/ontour/page/2/">', "")
    # The zeros are hidden attributes and nothing is displayed, so this is never "no news".
    assert "does not say" in invoke(6, empty)["error"]["message"]
    beyond = last.replace(F["card"].replace("December 2026", "December 2003"), "").replace(
        'data-max-pages="2" data-start="25" data-end="25"', 'data-max-pages="0" data-start="0" data-end="0"')
    assert beyond != last
    invoke(6, beyond, "--page", "2")
    for note in ("<a class='next' href='/news-category/ontour/page/4/'>&rarr;</a>", "<p>Unable to load more listings</p>"):
        invoke(6, last.replace("</main>", note + "</main>"), "--page", "2")
    invoke(2, PAGE, "--query", "absent")
    invoke(2, PAGE, "--query", " ")
    invoke(2, PAGE, "--page", "0")
    invoke(6, PAGE, "--page", "2")
    assert cli.lookup(["other"])["error"]["code"] == 2
    for bad in ("", PAGE[:-8], PAGE.replace("text-basic", "other"), PAGE.replace("ontour/", "release/"),
                PAGE.replace("2026</div>", "2099</div>"), PAGE.replace("next", "prev"),
                PAGE.replace('end="1"', 'end="2"'), PAGE.replace(F["card"], ""),
                PAGE.replace(F["card"], F["card"] * 2).replace('end="1"', 'end="2"')):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    raise SystemExit(main())
