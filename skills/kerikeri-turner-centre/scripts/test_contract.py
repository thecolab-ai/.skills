#!/usr/bin/env python3
"""Offline regression checks for Turner Centre calendar."""
import cli
from contextlib import redirect_stdout
import io
import json
import runpy
from unittest.mock import patch

from smoke_test import ROOT, PAGE, cli, fixture
from contract_test import audit_skill


def check(page, expected, *args):
    with patch.object(cli, "fetch", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
        data = json.loads(out.getvalue())
        assert code == expected, data
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == code and not data["results"]
        if page is None:
            fetch.assert_not_called()
        return data


def check_subtitles():
    subtitle = PAGE.replace("Example Show", "Tāne’s Band: LIVE")
    row, = check(subtitle, 0, "--title", "Tane's Band–Live")["results"]
    assert row["title"] == "Tāne’s Band: LIVE"
    assert check(subtitle, 0, "--title", "Band: LIVE")["results"] == [row]
    assert check(subtitle, 0, "--title", " : ")["results"] == [row]
    check(PAGE, 2, "--title", ":")


def check_paging():
    check(None, 2, "--page", "2")
    for control in ("<a class='mec-next-page' href='?page=2'>Next</a>",
                    '<nav CLASS = "foo mec-pagination">2</nav>', '<button class=mec-load-more>More</button>'):
        check(PAGE.replace("</html>", control + "</html>"), 6)


def check_card_boundaries():
    changed = PAGE.replace("<article ", "<div ", 1).replace("</article>", "</div>", 1)
    check(changed, 6)
    bad = PAGE.replace("mec-event-article", "mec-event-article-placeholder", 1)
    assert check(bad, 0)["meta"]["skipped"] == ["Card 1: Example Show"]


def check_conflicts():
    first = PAGE[PAGE.index("<article"):PAGE.index("</article>") + len("</article>")]
    repeat = check(PAGE.replace(first, first + first), 0)
    assert repeat["meta"]["skipped"] == ["Card 2: Example Show"]
    for changed in (first.replace("$24", "$240"), first.replace("7:00 pm", "8:00 pm")):
        page = PAGE.replace(first, first + changed)
        data = check(page, 0)
        assert data["results"] == repeat["results"][1:]
        assert data["meta"]["skipped"] == ["Card 1: Example Show", "Card 2: Example Show"]
        check(page, 6, "--title", "Example")


def checks():
    check_subtitles()
    check_paging()
    check_card_boundaries()
    check_conflicts()
    check(PAGE + '<link rel="nofollow next" href="/part2">', 6)
    blank = PAGE.split("<article")[0] + PAGE.rsplit("</article>", 1)[1]
    empty = blank.replace(" mec-util-hidden", "")
    check(empty.replace("</html>", "<p>Service unavailable</p></html>"), 6)
    zero = check(empty, 0)
    assert not zero["results"] and "No events listed" in zero["meta"]["warning"]
    check(empty.replace('id="mec_skin_no', 'hidden id="mec_skin_no'), 6)
    check(empty.replace('id="mec_skin_no', 'style="display:none" id="mec_skin_no'), 6)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL.rstrip("/"))
        assert cli.lookup([])["results"]
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL + "?page=2")
        assert cli.lookup([])["error"]["code"] == 6
    check(blank, 6)
    check(empty.replace("No event found!", "Unavailable"), 6)
    check(PAGE.replace("mec-event-article", "changed"), 6)
    check(empty.replace("</html>", "<a rel='next'></a></html>"), 6)
    fixture()
    check(None, 2, "--title", " ")
    check(None, 2, "--date", "2027-02-29")
    check(PAGE, 2, "--title", "missing")
    check(PAGE, 2, "--date", "2027-01-23")
    data = check(PAGE, 0, "--title", "sHoW")
    with patch.object(cli, "fetch", return_value=PAGE), redirect_stdout(io.StringIO()) as out:
        runpy.run_path(str(ROOT / "scripts/smoke_test.py"), run_name="__main__")
    assert "[PASS] live events 2027-01-22 2 verified 0 skipped" in out.getvalue()
    assert check(PAGE, 0, "--date", "2027-01-22")["results"] == data["results"][1:]
    for old, new in (("Fri 18", "Sat 18"), ("Dec 2026", "Dec 2025"), ("7:00 pm", "13:88"),
                     ("$24", "<del>$24</del>"), ("$24", "<s>$24</s>"), ("$24", "<strike>$24</strike>"),
                     ("$24", '<span style="text-decoration:line-through">$24</span>'), ("$24", "\ufffd24"),
                     ("Test Hall", ""), ("mec-event-article", "changed"), ("mec-time-details", "new"), ("$9", "$"),
                     ("2026-12-18", "2026-12-19"), ("www.iticket.co.nz", "invalid.example")):
        bad = PAGE.replace(old, new, 1)
        good = check(bad, 0)
        assert good["results"] == data["results"][1:]
        for doc in (good, check(bad, 6, "--title", "Example")):
            meta = doc["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == ["Card 1: Example Show"]
    for bad in ("", PAGE[:-15], PAGE.replace("</article>", "", 1), PAGE.replace("mec-event-title", "new"),
                PAGE + '<a rel="next">More</a>', PAGE + '<div class="mec-load-more-button">'):
        check(bad, 6)
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert check(limited, 4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import NZ, datetime
    assert datetime(2027, 1, 1, tzinfo=NZ).tzname() == "NZDT"
    assert datetime(2026, 7, 1, tzinfo=NZ).tzname() == "NZST"
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
