#!/usr/bin/env python3
"""Check partial series, unknown dates, search and failures offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import CARD, fixture, page
from contract_test import audit_skill


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 1, tzinfo=tz)


def check(*args, html=page(), expected=0, failure=None):
    with patch.object(cli, "datetime", Fixed), patch.object(cli, "fetch_text", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    empty = page("", True)
    check("national", html=page(f"<!--{CARD}-->", True), expected=6)
    check("national", html=page(CARD, True).replace("<article>", "<aside>"), expected=6)
    check("national", html=page("Unavailable", True), expected=6)
    state = page("").replace("SA Championship Series, featuring one", "SA Championship Series, featuring zero")
    check("sa", html=state, expected=6)
    check("national", html=empty, expected=6)


def check_cards():
    intro = "Every Australian Championship event is also a World Championship Qualifying Event"
    national = page(intro + CARD.replace("Sprint", "Sprint Distance") + CARD.replace("Sprint", "Supersprint"), True)
    data = check("national", "--match", "Sprīnt–Triathlon", html=national)
    assert [r["discipline"] for r in data["results"]] == ["Sprint Distance Triathlon"]
    assert data["meta"]["series_qualification"] == intro
    for wording in ("Not " + intro, intro + " except the sprint.", "<script>" + intro + "</script>"):
        assert check("national", html=page(wording + CARD, True))["meta"]["series_qualification"] is None
    unrelated = page(CARD, True).replace("<h2>", intro + "<h2>")
    assert check("national", html=unrelated)["meta"]["series_qualification"] is None
    with patch.object(cli, "datetime", Fixed), patch.object(cli, "fetch_text", return_value=national):
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["national"]) == 0 and intro in out.getvalue()
    assert check("sa", "--match", "Sprint Distance Triathlon")["meta"]["series_qualification"] is None
    for bad in (CARD.replace("event-date", "other"), CARD.replace("MAR", "\ufffd"),
                CARD.replace("Example Bay", "Example &#xfffd;")):
        mixed = page(CARD + bad.replace("Test Race", "Other Race"), True)
        info = check("national", html=mixed)["meta"]
        assert info["returned"] == info["skipped_count"] == 1 and info["partial"]
        assert "Other Race" in info["skipped"][0]["label"]
        check("national", "--match", "Other Race", html=mixed, expected=6)
    check("national", html=page(CARD + '<div class="event-date"></div>', True), expected=6)


def check_substring():
    cards = page(CARD + CARD.replace("Sprint", "Supersprint"), True)
    assert check("national", "--match", "sprint triathlon", html=cards)["meta"]["returned"] == 1
    both = check("national", "--substring", "Sprīnt–Triathlon", html=cards)
    assert [r["discipline"] for r in both["results"]] == ["Sprint Triathlon", "Supersprint Triathlon"]
    check("national", "--substring", " ", html=cards, expected=2)
    check("national", "--substring", "bay", "--match", "bay", html=cards, expected=2)


def check_redirects():
    url = cli.NATIONAL
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", alternate)):
        assert cli.fetch_text(url) == "page"
    for final in (url + "archive", url + "?page=2"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", final)):
            try:
                cli.fetch_text(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different listing")


if __name__ == "__main__":
    check_substring()
    check_cards()
    check_redirects()
    check_empty()
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    old, info = cli.parse(page(), "sa", datetime(2028, 1, 1).date())
    assert old and "years have passed" in info["note"]
    data = check("national", "--match", "BAY", html=page(CARD + CARD.replace("Sprint", "Standard"), True))
    assert len(data["results"]) == 2 and not data["meta"]["partial"]
    row, = check("SA", html=page(CARD.replace("19", "TBC").replace("MAR", "")))["results"]
    assert row["date"] is None and row["date_label"] == "TBC 2027"
    late = check("sa", html=page(CARD + CARD.replace("2027", "2026")))["meta"]
    assert late["partial"] and late["count_conflict"] and late["dates_out_of_order"]
    for args in [["wa"], ["sa", "--match", "absent"], ["sa", "--match", " "]]:
        check(*args, expected=2)
    for broken in [CARD.replace("19", "32"), CARD.replace("2027", "2025"), CARD.replace("entry-title", "kind")]:
        meta = check("sa", html=page(CARD + broken))["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        check("sa", "--match", "missing", html=page(CARD + broken), expected=6)
    for bad in ["", page(""), page()[:-15], page().replace("26/27", "23/24"), page().replace("SA Championship", "XX"),
                page().replace("article:modified_time", "published"), page().replace("</html>", '<a rel="next"></a></html>')]:
        check("sa", html=bad, expected=6)
    check("sa", expected=4, failure=cli.nzfetch.Blocked("403"))
    check("sa", expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check("sa", expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
