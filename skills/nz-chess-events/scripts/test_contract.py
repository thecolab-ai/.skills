#!/usr/bin/env python3
"""Offline repository and chess calendar contracts."""
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
import json
import cli
import sys
from pathlib import Path

from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_cards(sample):
    for link in ('<a rel = "next">', '<link rel=next href="?page=2">', '<a rel="nofollow next">'):
        with patch.object(cli, "fetch_reply", return_value=sample.replace("</main>", link + "</main>")):
            assert run()[0] == 6
    # A tag outside the last listing must not be attributed to that event.
    extra = '<div class="event_listing_category-grand-prix"></div>'
    with patch.object(cli, "fetch_reply", return_value=sample.replace("<!--", extra + "<!--")):
        assert run("--search", "Grand Prix")[0] == 2
    wrapper = '<div class="event_listing post-123 event_listing_category-grand-prix">'
    tagged_card = sample.replace("<a href=", wrapper + "<a href=", 1).replace("</a>", "</a></div>", 1)
    with patch.object(cli, "fetch_reply", return_value=tagged_card):
        assert run("--search", "Grand Prix")[1]["results"][0]["title"].startswith("2027 Oceania")
    tagged = sample.replace('class="wpem-event-action-url ',
                            'class="wpem-event-action-url event_listing_category-grand-prix event_listing_category-local-event ', 1)
    with patch.object(cli, "fetch_reply", return_value=tagged):
        code, data = run("--search", "Grand–Prīx", "--on", "2027-01-26")
        assert code == 0 and len(data["results"]) == 1
        assert data["results"][0]["categories"] == ["grand-prix", "local-event"]
        assert run("--search", "Mt Maunganui")[1]["results"][0]["title"].startswith("21st")
        assert run("--search", "near Moun")[0] == 0
        assert run("--search", "Local Event", "--on", "2027-02-14")[0] == 2
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["--search", "Grand Prix"]) == 0
        assert "grand-prix" in out.getvalue()
    with patch.object(cli, "fetch_reply", return_value=sample.replace("Mount Maunganui", "Mt Wellington")):
        assert run("--search", "Mount Wellington")[1]["results"][0]["title"].startswith("21st")
    for old, new, skipped in (
        ("January 27", "January 21", "2027 Oceania Zonal Chess Championships"),
        ("03:00 PM", "TBA", "2027 Oceania Zonal Chess Championships"),
        ("wpem-event-date-time-text", "missing", "2027 Oceania Zonal Chess Championships"),
        ("wpem-heading-text", "missing", "event 1"),
        ("jim-benson-memorial/", "2027-oceania-zonal-chess-championships/", "Jim Benson Memorial"),
        ("15 Cathedral Lane, Napier CBD, Napier", "", "Jim Benson Memorial"),
        ("wpem-event-action-url", "missing", "2027 Oceania Zonal Chess Championships"),
    ):
        with patch.object(cli, "fetch_reply", return_value=sample.replace(old, new, 1)):
            code, data = run()
            m = data["meta"]
            assert code == 0 and m["listed"] == 3 and m["returned"] == len(data["results"]) == 2
            assert m["skipped_count"] == 1 and m["skipped"] == [skipped] and skipped in m["warning"]
            assert run("--search", "unknown")[0] == 6
            assert run("--search", "Rapid")[1]["meta"]["skipped"] == [skipped]
    old = sample.replace("2027", "2020").replace("06:00 PM", "TBA")
    with patch.object(cli, "fetch_reply", return_value=old):
        assert "have passed" not in run()[1]["meta"]["warning"]


if __name__ == "__main__":
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    check_cards(sample)
    for final, code in ((cli.URL.rstrip("/"), 0), (cli.URL + "other", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", final)):
            assert run()[0] == code
    blank = sample.split('<div class="wpem-event-box-col')[0] + "</div>" + sample.rsplit("</div>", 1)[1]
    for marker in ("Unavailable", "<a rel='next'></a>"):
        with patch.object(cli, "fetch_reply", return_value=blank.replace("</div>", marker + "</div>")):
            assert run()[0] == 6
    with patch.object(cli, "fetch_reply", return_value=blank):
        assert run()[0] == 6
    hidden = sample.replace('data-per_page="20">', 'data-per_page="20"><!--').replace(
        '<!-- .wpem-event-listings-instance', '--><!-- .wpem-event-listings-instance')
    with patch.object(cli, "fetch_reply", return_value=hidden):
        assert run()[0] == 6
    with patch.object(cli, "fetch_reply", return_value=sample.replace("2027", "2020")):
        code, data = run("--search", "Chrístchurch")
        assert code == 0 and "have passed" in data["meta"]["warning"]
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
