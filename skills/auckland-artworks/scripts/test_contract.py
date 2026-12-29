#!/usr/bin/env python3
"""Verify artwork fields and pages offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
CARD, DETAIL = SAMPLE["card"], SAMPLE["detail"]
EXAMPLE_RECORD = "5969/carved-native-staff"


def invoke(code, response, *args):
    with patch.object(cli, "fetch_text") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = response
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    row, = invoke(0, CARD, "search", "carving")["results"]
    assert row["key"] == EXAMPLE_RECORD and row["production_date"] == "circa 1865" and row["artist"] == "Example"
    assert row["artist_urls"] == [cli.URL + "/artist/1/example"]
    artists = ('<dt>Artist</dt><dd><a href="/explore/art-and-artists/artist/1/example">Example</a> (after) '
               '<a href="/explore/art-and-artists/artist/2/second">Second</a></dd>')
    linked = DETAIL.replace("<dl>", "<dl>" + artists)
    work, = invoke(0, linked, "show", EXAMPLE_RECORD)["results"]
    assert work["artist"] == "Example (after) Second"
    assert work["artist_urls"] == [cli.URL + "/artist/1/example", cli.URL + "/artist/2/second"]
    detail, = invoke(0, DETAIL, "show", EXAMPLE_RECORD)["results"]
    assert detail["artist_urls"] == []
    second_card = CARD[CARD.index('<div class="group relative block">'):].replace("5969/", "5971/")
    mixed = CARD.replace("1 result", "2 results").replace("</html>", second_card.replace("circa 1865", ""))
    partial = invoke(0, mixed, "search", "carving")
    assert partial["results"] == [row]
    meta = partial["meta"]
    assert meta["skipped_count"] == 1 and meta["skipped"] == ["card 2 5971/carved-native-staff"]
    assert "5971/" in meta["warning"] and not meta["paging_complete"] and meta["total"] == 2
    invoke(6, mixed.replace("circa 1865", ""), "search", "carving")
    # The unreadable date on card two cannot hide a repeated catalogue number.
    invoke(6, mixed.replace("5971/carved-native-staff", "5969/different-slug"), "search", "carving")
    invoke(0, DETAIL.replace(EXAMPLE_RECORD, EXAMPLE_RECORD + "/"), "show", EXAMPLE_RECORD)
    assert detail["accession_no"] == "1983/22/17" and detail["dimensions"] == "211 x 96 mm"
    assert detail["display_status"] == "Not on display" and detail["medium"] is None
    assert row["url"] == detail["url"] and row["title"] == detail["title"]
    second = '<button aria-label="Page 2" aria-current="page">2</button>' + CARD.replace("1 result", "13 results")
    info = invoke(0, second, "search", "carving", "--page", "2")["meta"]
    assert info["pages"] == 2 and info["next_page"] is None and not info["paging_complete"]
    invoke(6, second, "search", "carving")
    invoke(6, second.replace("</html>", '<button aria-label="Next page"></button></html>'),
           "search", "carving", "--page", "2")
    beyond = CARD.split('<div class="group relative block">')[0].replace("1 result", "192 results")
    beyond += '<button aria-label="Page 16">16</button></html>'
    invoke(2, beyond, "search", "carving", "--page", "17")
    invoke(6, beyond, "search", "carving", "--page", "16")
    invoke(6, second.replace("13 results", "25 results"), "search", "carving", "--page", "2")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(2, CARD, "search", " ")
    invoke(2, CARD, "search", "carving", "--page", "0")
    invoke(2, CARD, "show", "../other")
    invoke(6, CARD.replace("1 result", "0 results"), "search", "carving")
    invoke(6, CARD, "search", "other")
    invoke(6, DETAIL, "show", "5971/carved-native-staff")
    invoke(6, "<!--" + DETAIL + "--></html>", "show", EXAMPLE_RECORD)
    for bad in ("", CARD[:-7], CARD.replace("1 result", "2 results"), CARD.replace("Artwork", "Artist")):
        invoke(6, bad, "search", "carving")
    for bad in (DETAIL.replace("Copyright", "Old"), DETAIL.replace("Display status", "Title"), CARD):
        invoke(6, bad, "show", EXAMPLE_RECORD)
    invoke(4, cli.nzfetch.Blocked("403"), "show", EXAMPLE_RECORD)
    invoke(5, cli.nzfetch.FetchError("unavailable"), "show", EXAMPLE_RECORD)
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "show", EXAMPLE_RECORD)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] record identity, paging, empty pages, display, rights and fetch errors")
    return 0


def check_empty():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    args = ["search", "zzqxwvv983117"]
    url = cli.URL + "?sort_by=relevance&limit=12&page=1&keywords=" + args[1]
    for final in (cli.URL, url.replace("page=1", "page=2"), url.replace(args[1], "other"), url + "&page=2"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "", final)):
            assert cli.lookup(args)["error"]["code"] == 6
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "", url)), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no works listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    invoke(2, empty, *args, "--page", "2")
    invoke(0, empty.replace(args[1], "maintenance"), "search", "maintenance")
    for bad in (empty.replace("</html>", "Internal server error</html>"),
                empty.replace(args[1], ""), empty.replace("searchbox", "hidden"), empty.replace("polite", ""), empty.replace("</html>", "Unavailable</html>"),
                empty.replace("</html>", "<a rel='next'>Next</a></html>"),
                CARD.replace("group relative block", "work").replace("1 result", "0 results")):
        invoke(6, bad, *args)


if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
