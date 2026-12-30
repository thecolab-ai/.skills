#!/usr/bin/env python3
"""Guard programme pagination, local dates, search and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, card, check_fixture, fixture, page
from contract_test import run_contract_test


EMPTY = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
SEARCH = ("--keyword", "Zzxqvbotany")


def check_paging():
    empty = fixture(EMPTY, *SEARCH, final=cli.LISTING + "/?keywords=Zzxqvbotany")
    for final in [cli.LISTING, cli.LISTING + "?keywords=other", cli.BASE + "?keywords=Zzxqvbotany"]:
        assert fixture(EMPTY, *SEARCH, final=final)["error"]["code"] == 6
    assert empty["results"] == [] and "No shows listed" in empty["meta"]["warnings"][-1]
    first = card(SAMPLE)
    other = card(dict(SAMPLE, dates="20 Jan 2025", path="exhibitions/example"))
    doc = page(first + other + SAMPLE["pager"])
    with patch.object(cli, "SIZE", 2):
        assert fixture(doc, "--page", "2", final=cli.LISTING)["error"]["code"] == 6
        data = fixture(doc, "--page", "2")
        assert data["results"][1]["ended_before_today"] and len(data["meta"]["warnings"]) == 3
        assert data["meta"]["partial"] and data["meta"]["next_page"] == 3 and data["meta"]["pages"] == 4
        assert data["meta"]["total"] is None and data["meta"]["source_url"].endswith("?page=1")
        for changed in [doc.replace(other, ""), doc.replace("?page=2", "?page=0"),
                        doc.replace(other, first), doc.replace(SAMPLE["pager"], "")]:
            assert fixture(changed, "--page", "2")["error"]["code"] == 6
        assert fixture(doc, "--page", "3")["error"]["code"] == 6
        last = SAMPLE["pager"].split('<li class="pager__item pager__item--next')[0] + "</ul>"
        data = fixture(page(first + last), "--page", "2")
        assert data["meta"]["partial"] and data["meta"]["next_page"] is None


def check_listings():
    first = card(SAMPLE).replace('href="/space"', 'href="/arts-culture-theatres/space/example"')
    other = card(dict(SAMPLE, title="Another", path="event/another"))
    # Losing a card boundary must not produce an invented total or skip position.
    merged = page(first + other.replace("listing__item", "changed") + card(dict(SAMPLE, path="event/third")))
    assert fixture(merged)["error"]["code"] == 6
    for broken in (other.replace("Sample Hall", ""), other.replace("21 Dec", "22 Dec", 1),
                   other.replace("Sample Hall", "Sample H\ufffdll"),
                   other.replace("listing__title", "missing")):
        data = fixture(page(first + broken))
        row, = data["results"]
        assert row["venue_url"] == cli.BASE + "space/example"
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
        assert meta["skipped"][0]["position"] == 2 and "Skipped" in str(meta["warnings"])
        if "listing__title" in broken:
            assert meta["skipped"][0]["title"] == "Another"
    assert fixture(page(other))["results"][0]["venue_url"] is None
    data = fixture(page(first + other + other))
    assert data["meta"]["skipped_count"] == 2 and len(data["results"]) == 1
    reply = (page(first + other + other).encode(), "text/html", cli.LISTING)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 2" in out.getvalue() and cli.BASE + "space/example" in out.getvalue()
    for term, applied in [("Mōtown – Live", "Motown - Live"), ("Comin’ To Ya", "Comin' To Ya"),
                          ("Erth's Dinosaurs", "Erth’s Dinosaurs"), ("“Mōtown”", "Motown")]:
        args = ["--keyword", term]
        initial = EMPTY.replace(SEARCH[1], term)
        urls = [cli.query(["--keyword", t])[1] for t in (term, applied)]
        replies = [(initial.encode(), "text/html", urls[0]),
                   (page(first, applied).encode(), "text/html", urls[1])]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            data = cli.read(args)
        assert len(data["results"]) == 1 and data["meta"]["keyword"] == term
        assert data["meta"]["source_url"] == urls[1] and data["meta"]["applied_keyword"] == applied
        assert fixture(page(first, term), *args)["meta"]["applied_keyword"] == term
        # A dropped query must not start a retry.
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(EMPTY.encode(), "text/html", urls[0])) as fetch:
            assert cli.read(args)["error"]["code"] == 6 and fetch.call_count == 1


def check_errors():
    doc = page(card(SAMPLE))
    for bad in ["", doc[:-10], doc.replace("21 Dec", "22 Dec", 1), doc.replace("2027", "2024"),
                doc.replace("Sample Hall", ""), doc.replace("event/example", "other/unknown"), page("")]:
        assert fixture(bad)["error"]["code"] == 6
    assert fixture(doc, "--keyword", "ignored")["error"]["code"] == 6
    reply = (EMPTY.encode(), "text/html", cli.query(SEARCH)[1])
    for flags in (["--json"], []):
        args = [*SEARCH, *flags]
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No shows listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    assert fixture(EMPTY, *SEARCH, "--page", "2")["error"]["code"] == 2
    # Beyond the last page Drupal displays the empty message and the final pager.
    pager = ('<nav class="pager" role="navigation"><h4>Pagination</h4>'
             '<ul class="pagination pager__items">'
             '<li class="pager__item pager__item--previous"><a href="?page=4" '
             'title="Go to previous page">Previous</a></li>'
             '<li class="pager__item is-active current"><span>Current page</span>6</li>'
             '</ul></nav>')
    beyond = EMPTY.replace("Zzxqvbotany", "").replace("</main>", pager + "</main>")
    assert fixture(beyond, "--page", "7")["error"]["code"] == 2
    for n in ("1", "5", "6"):
        assert fixture(beyond, "--page", n)["error"]["code"] == 6
    for bad in (beyond.replace("?page=4", "?page=0"),
                beyond.replace("?page=4", "/another-programme?page=4"),
                beyond.replace("?page=4", "?page=4&amp;keywords=lost"),
                beyond.replace("</ul>", '<li class="pager__item--next">Next</li></ul>'),
                beyond.replace("Try changing", "Maintenance. Try changing")):
        assert fixture(bad, "--page", "7")["error"]["code"] == 6
    for bad in ["<!--" + EMPTY + "-->", EMPTY.replace("</main>", "<a rel='next'></a></main>"),
                EMPTY.replace("</main>", '<nav class="pager">Maintenance</nav></main>'),
                EMPTY.replace("Try changing", "Maintenance. Try changing")]:
        assert fixture(bad, *SEARCH)["error"]["code"] == 6
    for extra in (f"<script>{cli.EMPTY}</script>", cli.EMPTY + "<a rel='next'></a>"):
        assert fixture(page(extra))["error"]["code"] == 6
    for extra in ('<link rel = "alternate NEXT" href="?p=2"></html>', '<a rel=next href="?p=2"></a></html>'):
        assert fixture(EMPTY.replace("</html>", extra), *SEARCH)["error"]["code"] == 6
    for args in [("--keyword", " "), ("--page", "0")]:
        assert fixture(doc, *args)["error"]["code"] == 2
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=error), redirect_stdout(out):
            assert cli.main(["--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check_fixture()
    check_paging()
    check_listings()
    check_errors()
    print("[PASS] dates, search, paging and outages")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
