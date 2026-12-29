#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import sys

import cli
from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_missing_cards():
    from smoke_test import invoke
    shell = '<html><ul id="eventsList" class="list-unstyled eventListWrap row p-1"></ul></html>'
    with patch.object(cli, "fetch_text", return_value=shell):
        assert invoke()[0] == 6


def check_redirects():
    url = cli.URL
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = b"sample", "text/plain", canonical
        assert cli.fetch_text(url) == "sample"
        for wrong in (url + "/other", url + "?page=2"):
            fetch.return_value = b"sample", "text/plain", wrong
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


def check_titles_and_cards():
    from smoke_test import FIXTURES, invoke
    card = (FIXTURES / "card.html").read_text().format(
        first="2099-05-11", last="2099-05-13", url=cli.ROOT + "sample")
    card = card.replace("Example &amp; Company", "King’s Stage").replace('="Music"', '="Music,Dance"')
    detail = ('<html><link rel="canonical" href="' + cli.ROOT + 'sample"><h1>King’s Stage</h1>'
              '<h4><i class="icon-watch"></i>Running Time</h4><p>90 minutes including interval</p>'
              '<ul class="pricingTable list-unstyled"><li>Full - $45</li></ul>'
              '<h4><i class="icon-pencil5"></i>Notes</h4><p><p>Age 12+<br>Front rows only</p></p>'
              '<div class="d-none">Hidden</div></html>')
    with patch.object(cli, "fetch_text", side_effect=[card, detail]):
        code, doc = invoke("--show", "“Kīng's–Stage”", "--date", "2099-05-13")
        assert not code, doc
        row, = doc["results"]
        assert row["show"] == "sample" and row["categories"] == ["Music", "Dance"]
        assert row["running_time"] == "90 minutes including interval"
        assert row["show_notes"] == "Age 12+ Front rows only"
    extra = detail.replace("</ul>", "<li>Student - TBC</li><li>Child - $</li></ul>")
    with patch.object(cli, "fetch_text", side_effect=[card, extra]):
        code, doc = invoke("--show", "sample")
        assert not code and doc["meta"]["partial"]
        row, = doc["results"]
        assert row["listed_prices"] == ["Full - $45"]
        assert row["skipped_price_count"] == 2 and "Student" in row["skipped_prices"][0]
        assert "incomplete" in row["price_warning"]
    with patch.object(cli, "fetch_text", side_effect=[card, detail.replace("$45", "$")]):
        assert invoke("--show", "sample")[0] == 6
    other = card.replace("sample", "other").replace("King’s Stage", "Second")
    with patch.object(cli, "fetch_text", side_effect=[card + other.replace("venue", "hall"), extra]), \
            redirect_stdout(StringIO()) as out:
        assert cli.main(["--show", "sample"]) == 0
    for text in ("Music, Dance", "90 minutes", "Age 12+", "Skipped 1 Second", "Skipped prices 2"):
        assert text in out.getvalue()
    for broken in (other.replace("11 May", "12 May"), other.replace("venue", "hall"),
                   other.replace("2099-05-11", "unknown"), other.replace("data-dates", "missing"),
                   other.replace("eventList", "other"), other + other):
        page = card.replace("</html>", broken)
        with patch.object(cli, "fetch_text", return_value=page):
            code, doc = invoke()
            assert not code and [r["show"] for r in doc["results"]] == ["sample"]
            meta = doc["meta"]
            assert meta["partial"] and meta["skipped_count"] == len(meta["skipped"]) == meta["listed"] - 1
            assert "Second" in meta["skipped"][0]
            assert invoke("--show", "other")[0] == 6
            assert invoke("--date", "2099-05-12")[0] == 6
    with patch.object(cli, "fetch_text", return_value=card + other.replace("Second", "King’s Stage")):
        assert invoke("--show", "Kings Stage")[0] == 2


def sample_show():
    from smoke_test import FIXTURES
    card = (FIXTURES / "card.html").read_text().format(
        first="2099-05-11", last="2099-05-13", url=cli.ROOT + "sample")
    detail = ('<html><link rel="canonical" href="' + cli.ROOT + 'sample"><h1>Example &amp; Company</h1>'
              '<ul class="pricingTable list-unstyled"><li>Full - $45</li></ul>'
              '<h4>Notes</h4><p>Age 12+</p><p>Front rows only</p><div>Unrelated</div></html>')
    return card, detail


def check_all_notes():
    from smoke_test import invoke
    with patch.object(cli, "fetch_text", side_effect=sample_show()):
        assert invoke("--show", "sample")[1]["results"][0]["show_notes"] == "Age 12+ Front rows only"


def check_struck_price():
    from smoke_test import invoke
    card, detail = sample_show()
    extra = detail.replace("</ul>", "<li>Student - <del>$20</del></li></ul>")
    with patch.object(cli, "fetch_text", side_effect=[card, extra]):
        code, doc = invoke("--show", "sample")
        assert code == 0 and doc["meta"]["partial"]
        row, = doc["results"]
        assert row["listed_prices"] == ["Full - $45"] and row["skipped_price_count"] == 1


def check_partial_title():
    from smoke_test import invoke
    card, detail = sample_show()
    broken = card.replace("sample", "other").replace("venue", "hall")
    with patch.object(cli, "fetch_text", side_effect=[card + broken, detail]) as fetch:
        assert invoke("--show", "Example & Company")[0] == 6
        assert fetch.call_count == 1


def check_damaged_duplicate():
    from smoke_test import invoke
    card, _ = sample_show()
    broken = card.replace("venue", "hall")
    other = card.replace("sample", "other").replace("Example &amp; Company", "Second")
    with patch.object(cli, "fetch_text", return_value=card + broken + other):
        code, doc = invoke()
        assert not code and [r["show"] for r in doc["results"]] == ["other"]
        assert doc["meta"]["skipped_count"] == 2


def check_page_path():
    from smoke_test import invoke
    card, _ = sample_show()
    with patch.object(cli, "fetch_text", return_value='<a href="/events/page/2/">Next</a>' + card):
        assert invoke()[0] == 6


if __name__ == "__main__":
    check_damaged_duplicate()
    check_all_notes()
    check_struck_price()
    check_partial_title()
    check_page_path()
    check_titles_and_cards()
    check_redirects()
    check_missing_cards()
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
