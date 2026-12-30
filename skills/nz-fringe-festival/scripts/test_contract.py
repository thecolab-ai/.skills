#!/usr/bin/env python3
"""Offline repository and Fringe schedule contracts."""
import json
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.BASE + "event/446:10603"
    reply = (b"page", "text/html")
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, canonical)):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, url.removesuffix("/") + "/maintenance")), \
            TestCase().assertRaisesRegex(ValueError, "Redirect"):
        cli.fetch_text(url)


def check_programme():
    from smoke_test import run
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    card = (root / "card.html").read_text()
    other = card.replace("10459", "10460").replace("Thistle Hall", "Other")
    with patch.object(cli, "fetch_text") as fetch:
        for bad in (other.replace("Other", "Changed"), other.replace("<small>", "<s>")):
            fetch.return_value = card + other + card + bad + "</html>"
            code, data = run("--search", "Thīstle—Hall")
            assert code == 0 and data["meta"]["skipped"] == ["446:10460"]
            assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 1
            assert run("--search", "Other")[0] == 6

    page = (root / "calendar.html").read_text()
    info = "".join(f'<li><span><img src="/images/{icon}.svg"> </span>{value}</li>'
                   for icon, value in (("subvenue", "Top &amp; Side"), ("icon_duration", "45 minutes"),
                                       ("age-restriction", "16+"), ("calendar", "14 February"),
                                       ("warning", "<div>Lights</div>")))
    page = page.replace("</body>", info + "</body>")
    args = ("--event", "446:10459")
    with patch.object(cli, "fetch_text", return_value=page.replace("1:00 pm", "1:00 am")):
        code, data = run(*args)
        meta = data["meta"]
        assert code == 0 and [r["performance_id"] for r in data["results"]] == ["446:38718"]
        assert meta["room"] == "Top & Side" and meta["duration"] == "45 minutes"
        assert meta["age_restriction"] == "16+" and meta["content_warning"] == "Lights"
        assert meta["date_label"] == "14 February"
        assert meta["skipped_count"] == 1 and "446:38717" in meta["warning"]

    with patch.object(cli, "fetch_text") as fetch:
        for body, flags in ((page, args), (card * 2 + "</html>", ("--search", "Circus"))):
            fetch.return_value = body.replace("Little Top Circus", "Little Top Circus – CANCELLED")
            code, data = run(*flags)
            assert code == 0 and data["meta"]["cancelled_in_title"] == ["446:10459"]
            assert data["meta"]["warning"].startswith("Festival title marked CANCELLED")
        fetch.return_value = card * 2 + '<a href="/event/446:2"></a></html>'
        assert run("--search", "Thistle")[0] == 6

    target = cli.BASE + "event/446:10459/446:38717/"
    single = page[:page.index(',\n{"id":"446:38718"')] + page[page.index(']},"eventId"'):]
    for body, final, expected in ((single, target, 0), (page, target, 6),
                                  ((root / "unavailable.html").read_text(), target, 6),
                                  (single, target.replace("38717", "38718"), 6),
                                  (single, target + "?other", 6), (single.replace("10459", "1"), target, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final)):
            assert run(*args)[0] == expected


def check_edges():
    from smoke_test import run
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    page = (root / "calendar.html").read_text()
    args = ("--event", "446:10459")
    for suffix in (" CANCELLED", "—Cancelled", " (CANCELLED)"):
        with patch.object(cli, "fetch_text", return_value=page.replace("Circus", "Circus" + suffix)):
            assert run(*args)[1]["meta"].get("cancelled_in_title") == ["446:10459"]
    with patch.object(cli, "fetch_text", return_value=page.replace('"PHYSICAL"', '["PHYSICAL"]', 1)):
        code, data = run(*args)
        assert code == 0 and data["meta"]["skipped_count"] == 1
        assert data["results"][0]["performance_id"] == "446:38718"
    missing = cli.nzfetch.FetchError("not found")
    missing.status = 404
    with patch.object(cli, "fetch_text", side_effect=missing):
        assert run(*args)[0] == 2
        assert run("--search", "Circus")[0] == 5


if __name__ == "__main__":
    check_edges()
    check_redirects()
    check_programme()
    from smoke_test import run
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    raw = page.split("data-performances='")[1].split("'")[0]
    calendar = json.loads(raw)
    with patch.object(cli, "fetch_text") as fetch:
        fetch.return_value = page + '<link rel="alternate next">'
        assert run("--event", calendar["eventId"])[0] == 6
        ambiguous = '{"eventId":"446:99999999",' + raw[1:]
        fetch.return_value = page.replace(raw, ambiguous)
        assert run("--event", calendar["eventId"])[0] == 6
        calendar["times"] = {}
        fetch.return_value = page.replace(raw, json.dumps(calendar))
        assert run("--event", calendar["eventId"])[0] == 6
        calendar["dates"] = []
        fetch.return_value = page.replace(raw, json.dumps(calendar))
        assert run("--event", calendar["eventId"])[0] == 6
        fetch.return_value = "Event currently unavailable.</html>"
        assert run("--event", calendar["eventId"])[0] == 6
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
