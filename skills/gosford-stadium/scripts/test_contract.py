#!/usr/bin/env python3
"""Offline stadium and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import DETAIL, NOW, PAGE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=PAGE, detail=DETAIL, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep") as pause, patch.object(
            cli, "fetch", side_effect=[page, detail]) as fetch, redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if fetch.call_count > 1:
        pause.assert_called_once_with(10)
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--match", "DOUBLE")
    assert data["meta"]["paging_complete"] and data["meta"]["excluded_closures"] == 1
    assert len(data["results"]) == 1 and data["results"][0]["event_id"] == "first-game"
    concert = invoke("--match", "Disclosure", page=PAGE.replace("Demo Game", "Disclosure Live"))
    assert concert["results"][0]["event_id"] == "second-game"
    assert concert["meta"]["excluded_closures"] == 1
    past = invoke(page=PAGE.replace("Fri, 1 Jan 2027", "Thu, 1 Jan 2026"))
    assert "past" in past["meta"]["limitation"]
    selected = ["--detail", "first-game"]
    assert len(invoke(*selected)["results"][0]["timing_lines"]) == 3
    title = PAGE.replace("Demo Game", "ALW CCM v Wellington")
    for query in ("Mariners", "Centrāl Coast “Mariners” vs. Wellington", "CCM–v–Wellington"):
        assert invoke("--match", query, page=title)["results"][0]["event_id"] == "second-game"
    cinema = DETAIL.split("<p>Gates")[0] + (
        "<div><h3>Gates Open 6:15pm</h3></div>"
        "<p>We have entertainment from 6.15pm, with the movie starting at dusk. Other text!</p>"
        "</div><p>Kick Off 11pm</p></html>")
    info = invoke(*selected, detail=cinema)["results"][0]
    assert info["timing_lines"] == ["Gates Open 6:15pm"]
    assert info["timing_notes"] == ["We have entertainment from 6.15pm, with the movie starting at dusk."]
    invoke(*selected, detail=cinema.replace("</div>", "", 1), expected=6)
    pending = DETAIL.split("<p>Gates")[0] + "<p>Check back soon for more details!</p></div></html>"
    assert invoke(*selected, detail=pending)["results"][0]["timing_notes"] == ["Check back soon for more details!"]
    for damaged in (PAGE.replace("Sat, 2", "Sun, 2"), PAGE.replace("second-game/", "bad?/")):
        partial = invoke(page=damaged)
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["excluded_closures"] == 1
        assert meta["skipped"][0]["title"] == "Demo Game" and meta["skipped"][0]["position"] == 3
        assert [row["event_id"] for row in partial["results"]] == ["first-game"]
        invoke("--match", "Game", page=damaged, expected=6)
    partial = invoke(*selected, page=damaged, detail=cinema)
    with patch.object(cli, "lookup", return_value=partial), redirect_stdout(io.StringIO()) as out:
        assert cli.main(selected) == 0
    assert "Skipped cards 1" in out.getvalue() and "movie starting at dusk" in out.getvalue()
    blank = DETAIL.split("<p>Gates")[0] + "<p>Pending</p></div></html>"
    assert invoke(*selected, detail=blank)["results"][0]["timing_lines"] is None
    for args in (["--match", ""], ["--match", "unknown"], ["--detail", "../test"], ["--detail", "absent"]):
        invoke(*args, expected=2)
    for old, new in (("2026-11", "2028-11"),
                     ("first-game", "second-game"), ("<h3", "<h2"),
                     ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
        invoke(page=PAGE.replace(old, new), expected=6)
    invoke(*selected, detail=DETAIL.replace("Double", "Other"), expected=6)
    invoke(*selected, detail=DETAIL.replace("1 Jan", "8 Jan"), expected=6)
    invoke(*selected, detail=cli.nzfetch.Blocked("403"), expected=4)
    invoke(page="", expected=6)
    invoke(page=cli.nzfetch.Blocked("403"), expected=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


def check_empty_listing():
    from smoke_test import START, SAMPLE, card
    repeat = card("first-game", "Duplicate", "Fri, 1 Jan 2027")
    data = invoke(page=PAGE.replace("</html>", repeat + "</html>"))
    assert data["meta"]["skipped_count"] == 2 and data["results"][0]["event_id"] == "second-game"
    # The repeated ID is still readable when the second card loses its date.
    broken = repeat.replace("Fri, 1 Jan 2027", "")
    ambiguous = PAGE.replace("</html>", broken + "</html>")
    data = invoke(page=ambiguous)
    assert [r["event_id"] for r in data["results"]] == ["second-game"]
    assert [s["event_id"] for s in data["meta"]["skipped"]] == ["first-game"] * 2
    invoke("--detail", "first-game", page=ambiguous, expected=6)
    invoke(page=START + "</html>", expected=6)
    invoke(page=PAGE.replace("event-card__", "changed"), expected=6)
    post = '<li class="wp-block-post event type-event status-publish"></li>'
    invoke(page=PAGE.replace("</html>", post * 4 + "</html>"), expected=6)
    closures = "".join(card(*args) for args in SAMPLE["cards"] if "closure" in args[1].lower())
    assert closures
    invoke(page=START + closures + "</html>", expected=6)


def check_redirects():
    from unittest import TestCase
    url = cli.URL
    equivalent = cli.URL.rstrip("/")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch(url) == "page"
    for target in (cli.BASE, cli.BASE + "events/"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
