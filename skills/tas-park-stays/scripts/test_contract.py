#!/usr/bin/env python3
"""Check stays, fees, booking labels and unavailable pages offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

import cli
from smoke_test import CARD, PANEL, fixture, page
from contract_test import audit_skill

OTHER = CARD.replace("Sample Huts", "Other").replace("Sample-Huts", "Other")
DIRECTORY = page(CARD + OTHER)
STAY = cli.ROOT + "/explore-our-parks/sample/sample-huts"
CANONICAL = f'<link rel="canonical" href="{STAY.replace(cli.HOST, cli.HOST + ":443")}" />'


def stay(panel=PANEL):
    return page(CANONICAL + panel, "Sample Huts")


DETAIL = stay().replace("1/01", "1/07")


def check(*args, html=DIRECTORY, detail=DETAIL, final=STAY, expected=0):
    reply = detail if isinstance(detail, Exception) else (detail.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[html]) as index, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert not index.called or index.call_args.kwargs["same_page"] is True
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def duplicate_links():
    duplicate = CARD.replace("Sample Huts", "Duplicate").replace("Sample-Huts", "Other")
    html = page(OTHER + CARD + duplicate)
    data = check("huts", html=html)
    assert [row["name"] for row in data["results"]] == ["Sample Huts"]
    meta = data["meta"]
    assert meta["partial"] and meta["skipped_count"] == 2 and meta["total"] == 3
    assert [(r["card"], r["name"]) for r in meta["skipped"]] == [(1, "Other"), (3, "Duplicate")]
    check("Other", "--details", html=html, expected=6)


def withdrawn_conditions():
    for opening in ("del", "s", "strike", "span hidden", 'span style="display&#58;none"',
                    'span style="text-decoration-line: line-through !important"',
                    'span style="visibility: hidden"', 'span class="ms-rteStyle-StrikeThrough"'):
        markup = f"<{opening}>$12</{opening.split()[0]}>"
        check("huts", "--details", detail=DETAIL.replace("$12", markup), expected=6)
    for old, new in [("<tr>", '<tr style="display: none">'), ("Required", "<s>Required</s>"),
                     ('class="track-info"', 'class="track-info" hidden')]:
        check("huts", "--details", detail=DETAIL.replace(old, new), expected=6)


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    duplicate_links()
    withdrawn_conditions()
    with patch.object(cli, "ZoneInfo", side_effect=ZoneInfoNotFoundError("Australia/Hobart")):
        error = check(expected=3)["error"]
        assert error["type"] == "missing_configuration" and "Australia/Hobart" in error["message"]
    assert check("PARK")["meta"]["returned"] == 2
    assert check("Huts", "--details")["meta"]["latest_data"].endswith("+10:00")
    assert check("Sample Huts", "--details")["results"][0]["fees"].endswith("Limited season")
    missing = PANEL.split('<div class="track-info"><span><strong>')[0] + '</div></div></div><h2 class="off-left">About</h2>'
    row, = check("huts", "--details", detail=stay(missing))["results"]
    # The stay link may lead only to the page that names that address as its own.
    check("huts", "--details", final=cli.ROOT + "/Pages/Sample-Huts.aspx")
    for final in (cli.ROOT + "/", cli.ROOT + "/explore-our-parks/other", "https://example.org/explore-our-parks/sample/sample-huts"):
        check("huts", "--details", final=final, expected=6)
    check("huts", "--details", detail=DETAIL.replace(CANONICAL, ""), expected=6)
    assert row["fees"] is None and row["bookings"] is None
    for args in [["missing"], [" "], ["park", "--details"], ["--invalid"]]:
        check(*args, expected=2)
    partial = check(html=page(CARD + OTHER.replace("/Pages/", "/Broken/")))["meta"]
    assert partial["partial"] and partial["skipped_count"] == 1
    damaged = page(CARD + OTHER.replace("<h3>Other", "<h3>Oth\ufffdr"))
    meta = check("huts", html=damaged)["meta"]
    assert meta["returned"] == 1 and meta["partial"] and meta["skipped_count"] == 1
    assert meta["skipped"][0]["card"] == 2
    check("huts", "--details", detail=DETAIL.replace("Required", "Requ\ufffdred"), expected=6)
    for bad in ["", DIRECTORY[:-10], page(""), page(CARD * 2), page().replace("2026", "2099"),
                page().replace("</html>", '<a rel="next">Next</a></html>'),
                page().replace("</html>", "<a class='next' href='?page=2'>More</a></html>")]:
        check(html=bad, expected=6)
    for bad in [DETAIL.replace("Sample Huts", "Other"), DETAIL.replace("Fees:", "Rates:"),
                DETAIL.replace("</td>", ""), DETAIL.replace("Last modified", "Unknown")]:
        check("huts", "--details", detail=bad, expected=6)
    check(expected=4, html=cli.nzfetch.Blocked("403"))
    check("huts", "--details", expected=5, detail=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, html=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
