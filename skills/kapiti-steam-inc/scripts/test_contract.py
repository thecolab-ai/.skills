#!/usr/bin/env python3
"""Offline tour checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, final=cli.URL):
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke(SAMPLE, 2, "--find", "unknown")
    invoke(SAMPLE, 2, "--find", " ")
    invoke("", 6)
    assert invoke(SAMPLE, 0, "--find", "Paekākāriki")["meta"]["returned"] == 1
    invoke(SAMPLE.replace("</html>", '<a rel="nofollow next" href="/page/2/">Next</a></html>'), 6)
    assert invoke(SAMPLE, 0, "--find", "BLENHEIM")["meta"]["returned"] == 1
    for a, b in (("adultPrice", "seniorPrice"), ("Child", "Teen"), ("from $79", ""),
                 ("7th February | 4th April 2027", ""),
                 ("Sunday", "Monday"), ("3rd", "31st"), ("Departs:", "Time:"),
                 ("TicketPrices", "PriceGrid"), ("Blenheim", "Blen\ufffdeim")):
        damaged = SAMPLE.replace(a, b)
        result = invoke(damaged, 0)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 3
        assert meta["returned"] == 2 and len(result["results"]) == 2
        skipped = meta["skipped"][0]
        if a == "3rd":
            assert skipped["section"] == "announcement" and skipped["title"].startswith("The Gumboot")
        else:
            assert skipped["section"] == "featured" and skipped["title"] == "The Kekerengu Rail Cruise"
        failure = invoke(damaged, 6, "--find", skipped["title"])
        assert failure["meta"]["skipped"] == [skipped]
    for a, b in (("<h3>", "<h4>"), ("2026-12-15", "2027-12-15"), ("</html>", ""),
                 ("</html>", '<a rel="next">Next</a></html>')):
        assert a in SAMPLE
        invoke(SAMPLE.replace(a, b), 6)
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4)["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4)["error"]["retry_after"] == "15"


def check_text():
    page = SAMPLE.replace("<p><strong><span>Upcoming", "<p>Daily. Visit Ōtaki–Beach and Arthur’s Pass.</p>"
                          "<p><strong><span>Upcoming")
    for term in ("Otaki Beach", "Arthur's Pass"):
        row, = invoke(page, 0, "--find", term)["results"]
        assert row["matched_fields"] == ["description"]
        assert row["description_match"] == "Visit Ōtaki–Beach and Arthur’s Pass."
        assert row["departure"] == "3:20pm Blenheim"
    for term in ("February", "7 February", "4th April 2027"):
        row, = invoke(page, 0, "--find", term)["results"]
        assert row["matched_fields"] == ["upcoming_departures"] and row["date_passed"]
        assert "7th February | 4th April 2027" in row["upcoming_departures"]
    row, = invoke(page, 0, "--find", "3 April")["results"]
    assert row["matched_fields"] == ["date_label"] and row["section"] == "announcement"
    assert invoke(page.replace("4th April", "13th April"), 0, "--find", "3 April")["results"] == [row]
    assert invoke(page, 0, "--find", "April")["meta"]["returned"] == 2
    assert invoke(page, 0, "--find", "2027")["meta"]["returned"] == 3
    assert "Cannot verify" not in invoke(page, 2, "--find", "nowhere")["error"]["message"]
    duplicate = page.replace('</div>\n<div id="Newsletter">', '<h3>Signature High Tea Experiences</h3> '
                             '<p>Various Departures through 2027</p></div>\n<div id="Newsletter">')
    assert invoke(duplicate, 0)["meta"]["skipped"][0]["reason"] == "Duplicate listing"
    reply = duplicate.encode(), "text/html", cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main(["--find", "Otaki Beach"]) == 0
    assert "Skipped 1" in out.getvalue() and "Signature High Tea" in out.getvalue()
    assert "stops unconfirmed" in out.getvalue() and "Ōtaki–Beach" in out.getvalue()


def check_empty_listing():
    no_features = SAMPLE[:SAMPLE.index('<div class="Tour">')] + SAMPLE[SAMPLE.index('</div>\n<div class="FutureTravels">'):]
    # Keep the operator's heading and column markup when removing every card.
    headed = no_features.replace('<div class="FeatureTours">', '<div class="FeatureTours"><h2>Feature tours</h2> <hr />')
    columns = headed.replace('<div class="FutureTravels">',
                             '</div> <div class="col-md-4 col-md-offset-1"> <div class="FutureTravels">')
    assert invoke(headed, 0)["meta"]["returned"] == 2
    assert invoke(columns, 0)["meta"]["returned"] == 2
    invoke(headed.replace("Feature tours", "Unavailable"), 6)
    # Losing a card boundary must not merge two trips into one skipped record.
    card = SAMPLE[SAMPLE.index('<div class="Tour">'):SAMPLE.index('</div>\n<div class="FutureTravels">')]
    merged = SAMPLE.replace(card, card + card.replace('class="Tour"', 'class="Trip"'))
    invoke(merged, 6)
    def clear_announcements(page):
        return page[:page.index('<h3>Signature')] + page[page.index('</div>\n<div id="Newsletter">'):]
    empty = clear_announcements(no_features)

    invoke(empty, 6)
    invoke(SAMPLE.replace('class="Tour"', 'class="Trip"'), 6)
    invoke(empty.replace("<p></p>", "<p></p>Unavailable"), 6)
    invoke(SAMPLE, 6, final=cli.URL + "archive/")
    invoke(SAMPLE, 0, final=cli.URL.rstrip("/"))
    for page, count, note in [(no_features, 2, "No featured tours"), (clear_announcements(SAMPLE), 1, "No announcements")]:
        result = invoke(page, 0)
        assert len(result["results"]) == count and note in result["meta"]["warning"]


if __name__ == "__main__":
    check_text()
    check_empty_listing()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
