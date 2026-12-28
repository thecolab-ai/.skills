#!/usr/bin/env python3
"""Offline register card, page and error checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, source, *args, failure=None):
    with patch.object(cli, "fetch_text", return_value=source, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--page", "677", *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    page = fixture()
    found = probe(0, page, "--keyword", "geelong")
    assert found["meta"]["source_url"].endswith("?page=676")
    assert found["meta"]["total"] == 1 and found["meta"]["page_rows"] == 2
    assert found["meta"]["next_page"] is None and not found["meta"]["paging_complete"]
    assert probe(0, page, "--keyword", "mo-2026-002")["results"][0]["url"].endswith("/mo-2026-002")
    for term in ("“MŌ–2026–003”", "mo 2026 003", "Spīrit–of Tasmania V"):
        assert probe(0, page, "--keyword", term)["results"][0]["number"] == "MO-2026-003"
    for old, new, name in (("2026-10-15", "2026-10-16", "MO-2026-002"),
                           ("MO-2026-002", "", "mo-2026-002"),
                           ("__summary", "__other", "MO-2026-003"),
                           ("__title-link", "__other", "mo-2026-003")):
        broken = page.replace(old, new, 1)
        data = probe(0, broken)
        meta = data["meta"]
        assert meta["page_rows"] == 2 and meta["returned"] == meta["skipped_count"] == 1
        assert name in meta["skipped"][0] and name in meta["warning"]
        assert len(data["results"]) == 1
        assert name in probe(6, broken, "--keyword", "Unknown")["error"]["message"]
    # A bad date cannot hide a duplicate investigation link.
    duplicate = page.replace("mo-2026-002", "mo-2026-003")
    probe(6, duplicate.replace("2026-10-15", "2026-10-16"))
    probe(2, page, "--keyword", "Unknown")
    probe(2, page, "--keyword", "")
    probe(2, page, "--page", "0")
    probe(6, page, "--page", "2")
    probe(6, "")
    for old, new in (("__summary", "__other"),
                     ("</html>", ""), ("Current page", "Go to page"), ("mo-2026-002", "mo-2026-003"),
                     ('/investigations/', '//external.example/'), ('disabled title="Go to next page"',
                      'href="?page=677" title="Go to next page - page 678"><a href="?page=678" title="Go to last page"')):
        probe(6, page.replace(old, new))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

def check_empty():
    page = fixture()
    empty = (page.split('<div class="ct-promo-card')[0] + page[page.index("<nav"):])
    empty = empty.replace("page=676", "page=0").replace(">677<", ">1<")
    probe(6, empty, "--page", "1")
    reply = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    assert probe(0, reply, "--page", "1")["results"] == []
    probe(6, reply, "--page", "2")
    for bad in (reply.replace("</html>", "Unable to load</html>"),
                reply.replace("No results found", "Unavailable"), reply.replace("</html>", "<nav" + page.split("<nav")[1]),
                reply.replace("</html>", '<a rel="next">Next</a></html>'), "<!--" + reply + "-->"):
        probe(6, bad, "--page", "1")
    for final, code in ((cli.URL, 6), (cli.URL + "?page=0", 6), (cli.URL + "/?page=676", 0)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", final)):
            assert cli.lookup(["--page", "677"]).get("error", {}).get("code", 0) == code
    probe(6, empty.replace("<nav", "Error<nav"), "--page", "1")
    probe(6, empty.replace("</html>", '<a rel="next">Next</a></html>'), "--page", "1")
    probe(6, empty.replace("</html>", '<a class="ct-promo-card__title-link">Item</a></html>'), "--page", "1")
    probe(6, "<!--" + empty + "-->", "--page", "1")


if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
