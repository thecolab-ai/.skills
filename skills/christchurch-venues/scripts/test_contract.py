#!/usr/bin/env python3
"""Offline repository and Christchurch event contracts."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


import cli
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty_listing():
    from smoke_test import run

    sample = (Path(__file__).parents[1] / "tests/fixtures/sitemap.xml").read_text()
    index_only = sample.split("</url>")[0] + "</url></urlset>"
    conflict = sample.replace("2026-12-16", "2026-12-16</lastmod><lastmod>2026-12-17")
    with patch.object(cli, "fetch", return_value=conflict):
        code, data = run("--search", "foo")
        assert code == 0 and data["meta"]["skipped"] == ["foo-fighters"]
        assert [r["slug"] for r in data["results"]] == ["the-food-show"]
    for reply in (index_only, sample.split("<url>")[0] + "</urlset>", sample.replace("<url>", "<item>")):
        with patch.object(cli, "fetch", return_value=reply):
            assert run("--search", "foo")[0] == 6


def check_listing_details():
    from smoke_test import run

    root = Path(__file__).parents[1] / "tests/fixtures"
    sample = (root / "sitemap.xml").read_text()
    index = sample.replace("the-food-show", "bluey-s-big-play")
    with patch.object(cli, "fetch", return_value=index):
        assert run("--search", "Blūey’s Big–Play")[1]["results"][0]["slug"] == "bluey-s-big-play"
    for bad in (index.replace("2026-12-08", "broken"), index.replace("2026-12-08", "2099-12-08"),
                index.replace("<lastmod>2026-12-08</lastmod>", "")):
        with patch.object(cli, "fetch", return_value=bad):
            code, data = run("--search", "foo")
            assert code == 0 and data["meta"]["skipped"] == ["bluey-s-big-play"]
            assert data["meta"]["skipped_count"] == 1 and data["meta"]["indexed"] == 1
            assert run("--event", "bluey-s-big-play")[0] == 6
            assert run("--search", "bluey")[0] == 6
    with patch.object(cli, "fetch", return_value=index.replace("<loc>" + cli.PREFIX + "bluey-s-big-play</loc>", "")):
        assert run("--search", "foo")[1]["meta"]["skipped"] == ["sitemap entry 3"]
    extra = ('<div><p class="body-1 text-offset-y">Show Information</p></div>'
             '<div class="rich-text" data-testid="rich-text-block"><p>Saturday</p><ul><li>10am</li><li>1pm</li></ul></div>'
             '<div class="rich-text w-1/2 md:w-full md:col-span-2" data-testid="rich-text-block">'
             '<p>1 Example Street</p><p><a href="#"><span><u>GOOGLE MAPS</u></span></a></p></div>')
    marker = "<!-- Event Description -->"
    page = (root / "event.html").read_text().replace(marker, marker + extra)
    with patch.object(cli, "fetch", side_effect=[sample, page]):
        row, = run("--event", "foo-fighters")[1]["results"]
        assert row["show_information"] == "Saturday 10am 1pm"
        assert row["venue_address"] == "1 Example Street" and "Gates open" in row["information"]
    with patch.object(cli, "fetch", side_effect=[index.replace("2026-12-08", "broken"), page]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--event", "foo-fighters"]) == 0
        assert "Saturday 10am 1pm" in out.getvalue() and "1 Example Street" in out.getvalue()
        assert "Skipped 1" in out.getvalue() and "bluey-s-big-play" in out.getvalue()
    with patch.object(cli, "fetch", side_effect=[sample, page.replace("10am", "<del>10am</del>")]):
        assert run("--event", "foo-fighters")[1]["results"][0]["show_information"] is None
    clipped = page.replace(extra, '<div class="flex overflow-hidden">' + extra + '</div>')
    with patch.object(cli, "fetch", side_effect=[sample, clipped]):
        row, = run("--event", "foo-fighters")[1]["results"]
        assert row["venue_address"] == "1 Example Street" and row["show_information"]
    for wrapper in ("<!--{}-->", "<template>{}</template>", "<div hidden>{}</div>",
                    '<div class="hidden">{}</div>', '<div style="display: none">{}</div>'):
        with patch.object(cli, "fetch", side_effect=[sample, page.replace(extra, wrapper.format(extra))]):
            row, = run("--event", "foo-fighters")[1]["results"]
            assert row["show_information"] is None and row["venue_address"] is None, wrapper


def check_duplicate_slug():
    from smoke_test import run
    sample = (Path(__file__).parents[1] / "tests/fixtures/sitemap.xml").read_text()
    duplicate = sample.replace("the-food-show", "foo-fighters")
    for stamp in ("2026-12-16", "2026-12-08"):
        with patch.object(cli, "fetch", return_value=duplicate.replace(stamp, "bad")):
            assert run("--search", "foo")[0] == 6, stamp


def check_redirects():
    url = cli.INDEX
    body = (Path(__file__).parents[1] / "tests/fixtures/sitemap.xml").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "application/xml", url + "/")
        assert cli.fetch(url) == body
        fetch.return_value = (body.encode(), "application/xml", url + "/maintenance")
        try:
            cli.fetch(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_duplicate_slug()
    check_listing_details()
    check_redirects()
    check_empty_listing()
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
