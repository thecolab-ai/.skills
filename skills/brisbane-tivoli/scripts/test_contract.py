#!/usr/bin/env python3
"""Check the offline event fixtures and CLI contract."""
from pathlib import Path
import sys

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test


def check_guide():
    from datetime import date
    import cli
    guide = (Path(__file__).parents[1] / "tests/fixtures/guide.html").read_text()
    guide = guide.replace("Music Night", "Music &amp; Night").replace("With Example", "With Caligula's Horse")
    today = date(2027, 1, 15)
    assert cli.parse(guide, today, "Music and Night")["results"][0]["title"] == "Music & Night"
    assert cli.parse(guide, today, "and")["meta"]["returned"] == 2  # Band and the ampersand
    assert cli.parse(guide.replace("&amp;", "and"), today, "Music an")["meta"]["returned"] == 1
    partial = cli.parse(guide.replace('class="image-body"', 'class="other"', 1), today)
    assert partial["meta"]["skipped"] == ["Show 1 Sample Band"]
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["returned"] == 1


def check_details():
    from datetime import datetime
    from unittest.mock import patch
    import cli
    fixtures_dir = Path(__file__).parents[1] / "tests/fixtures"
    guide = (fixtures_dir / "guide.html").read_text().replace("With Example", "With Caligula's Horse")
    details = (fixtures_dir / "details.html").read_text()

    def run(*args, page=details, listing=guide):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli, "fetch_text", side_effect=[listing, page]) as fetch:
            clock.now.return_value = datetime(2027, 1, 15)
            data = cli.lookup(list(args))
            if fetch.call_count > 1:
                assert fetch.call_args.args[0] == cli.BASE + "/events/demo"
            return data

    assert run("--title", "Caligula’s Horse")["error"]["code"] == 2
    assert run("--search", "Cāligula’s Horse")["results"][0]["title"] == "Sample Band"
    assert run("--search", " ’ ")["error"]["code"] == 2
    assert run("--details")["error"]["code"] == 2
    assert run("--title", "m", "--details")["error"]["code"] == 2
    args = ("--title", "Band", "--details")
    row, = run(*args)["results"]
    assert row["performances"] == ["Fri 15 Jan 2027 Few Tickets Left Doors 6:00PM Start 7:00PM 18+",
                                   "Sat 16 Jan 2027 Sold Out Doors 9:00PM Start 9:30PM 18+"]
    assert row["price"] == "From $40" and row["info"] == ["Standing", "18+"]
    same = details.replace("Sat 16", "Fri 15").replace("2027-01-16", "2027-01-15")
    assert len(run(*args, page=same, listing=guide.replace("Sat 16", "Fri 15"))["results"][0]["performances"]) == 2
    ranged = guide.replace("Fri 15 Jan 2027 <sup>Few Tickets Left</sup><br />", "Fri 15 Jan - ")
    assert len(run(*args, listing=ranged)["results"][0]["performances"]) == 2
    partial = run(*args, page=details.replace("Sat 16", "Sat 45"))
    assert partial["results"][0]["performances"] == row["performances"][:1]
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert "Sample Band" in partial["meta"]["skipped"][0] and "2" in partial["meta"]["skipped"][0]
    for bad in ("Unavailable", details.replace("Sample Band", "Other"), details.replace("</html>", ""),
                details.replace("</html>", '<a rel="next" href="?page=2">More</a></html>'),
                details.replace("From $40", "<del>From $40</del>"),
                details.replace("Standing", '<span hidden>Standing</span>'),
                details.replace("Sat 16", "Sat 45").replace("Few Tickets Left", "Cancelled"),
                details.replace("event-performance flex", "changed"), details.replace("Sold Out", "Cancelled"),
                details[:details.rindex('<div class="event-performance flex">')] + "</div><hr /></body></html>"):
        assert run(*args, page=bad)["error"]["code"] == 6


def check_empty():
    import cli
    from unittest.mock import patch

    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/guide.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.BASE)):
        assert "Redirect" in cli.lookup([])["error"]["message"]
    # Removing cards simulates an incomplete guide, not a confirmed empty listing.
    start = page.index('<div class="image-container')
    end = page.rindex("</div>", 0, page.index('class="back-to-top'))
    blank = page[:start] + page[end:]
    for bad in (page.replace("image-container", "other"), blank, blank.replace("data-events>", "data-events>Unavailable")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_guide()
    check_details()
    check_empty()
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
