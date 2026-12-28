#!/usr/bin/env python3
"""Check sections, filters, partial results and failure handling offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import CARD, TOUR, fixture, page
from contract_test import audit_skill

OTHER = (CARD.replace("/sample/", "/other/").replace("Sample &amp; Study", "Other")
         .replace("5 Dec 2026 - 20 Mar 2027", "Ongoing").replace("Free entry", "Ticketed"))


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2027, 3, 20, tzinfo=tz)


def check(*args, html=page(CARD + OTHER), expected=0, failure=None, final=cli.URL):
    with patch.object(cli, "datetime", Fixed), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(html.encode(), "text/html", final), side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    assert check("current")["meta"]["total"] == 2
    row, = check("current", "--title", "Sāmple and Study")["results"]
    assert row["title"] == "Sample & Study"
    assert check("current", "--title", "Sample&Study", html=page(CARD.replace("&amp;", "and")))["results"]
    for bad in (CARD.replace('class="page-promo"', 'class="new"'),
                CARD.replace("exhibitions-list__item", "other")):
        partial = check("current", html=page(bad + OTHER))
        assert partial["meta"]["skipped"][0]["title"] == "Sample & Study"
        assert [r["title"] for r in partial["results"]] == ["Other"]
    duplicate = check("current", html=page(CARD + OTHER + CARD))
    assert [s["card"] for s in duplicate["meta"]["skipped"]] == [1, 3]
    assert duplicate["meta"]["returned"] == 1
    other_duplicate = page().replace(TOUR, TOUR * 2, 1)
    assert check("past", html=other_duplicate)["results"][0]["also_listed"] == ["touring"]
    check("current", html=page(OTHER + '<div class="page-promo"></div>'), expected=6)
    check("current", html=page().replace("</html>", "<link rel = next href='?page=2'></html>"), expected=6)
    encoded = CARD.replace("/sample/", "/arts-&amp;-crafts/")
    assert check("current", html=page(encoded))["results"][0]["url"].endswith("/arts-&-crafts/")
    row, = check("current", "--title", "OTHER")["results"]
    assert row["dates"] == "Ongoing" and row["entry"] == "Ticketed"
    assert check("past", html=page().replace("2027", "2020"))["results"][0]["also_listed"] == ["touring"]
    check("current", html=page(""), expected=6)
    check("upcoming", expected=6)
    check("current", final=cli.ROOT, expected=6)
    for args in [["other"], ["current", "--title", "missing"], ["past", "--title", " "]]:
        check(*args, expected=2)
    for broken in [CARD.replace("20 Mar", "19 Mar"), CARD.replace("20 Mar", "30 Feb"),
                   CARD.replace("human-date", "date"), CARD.replace("data cost", "data admission"),
                   CARD.replace("2027", "2020"), CARD.replace("/whats-on/", "https://example.org/")]:
        meta = check("current", html=page(OTHER + broken))["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        check("current", "--title", "sample", html=page(OTHER + broken), expected=6)
    for bad in ["", page()[:-10], page(CARD * 2), page().replace("Past exhibitions", "Archive"),
                page().replace("</html>", '<a rel="next">Next</a></html>')]:
        check("current", html=bad, expected=6)
    check("current", expected=4, failure=cli.nzfetch.Blocked("403"))
    check("current", expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check("current", expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
