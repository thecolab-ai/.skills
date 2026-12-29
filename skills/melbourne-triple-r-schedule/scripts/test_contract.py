#!/usr/bin/env python3
"""Offline checks for Triple R schedules and clock changes."""
import io
from contextlib import redirect_stdout
import json
from unittest.mock import patch

import cli
from smoke_test import DAY, PAGE, ROOT, fixture
from contract_test import audit_skill


def checks():
    fixture()
    with patch.object(cli, "fetch_text") as fetch:
        for args in ([], ["today"], ["2026-02-29"], ["20261225"], [DAY, "--page", "2"]):
            assert cli.lookup(args)["error"]["code"] == 2
        fetch.assert_not_called()
        for old, new in (("9am", "10am"), ("On The Blower", " "), ("on-the-blower", ""),
                         ("T12:00:00+11", "T12:00:00+10"), ("T12:00:00", "T08:00:00"),
                         ("T12:00:00", "T25:00:00"), ("<span>On", "<span hidden>On")):
            fetch.return_value = PAGE.replace(old, new)
            doc = cli.lookup([DAY])
            m = doc["meta"]
            assert m["partial"] and m["skipped"] == ["Slot 2"] and m["returned"] == 2, old
            assert m["source_url"].endswith("?date=" + DAY) and m["retrieved_at"].endswith("Z")
        for bad in ("", PAGE.replace(DAY, "2026-12-24", 1), PAGE.replace("</html>", ""),
                    PAGE.replace("<html>", '<html><a rel="next">Next</a>'),
                    PAGE.replace('class="list-view"', 'hidden class="list-view"')):
            fetch.return_value = bad
            assert cli.lookup([DAY])["error"]["code"] == 6
        fetch.return_value = PAGE.replace(
            "2026-12-25T12:00:00", "2026-12-26T04:00:00")
        assert not cli.lookup([DAY])["meta"]["partial"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        error = cli.lookup([DAY])["error"]
        assert error["code"] == 4 and error["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.lookup([DAY])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup([DAY])["error"]["code"] == 5
    zone = cli.ZoneInfo(cli.ZONE)
    for offset in ("10", "11"):
        cli.local(f"2026-04-05T02:00:00+{offset}:00", zone)
        try:
            cli.local(f"2026-10-04T02:00:00+{offset}:00", zone)
        except ValueError:
            continue
        raise AssertionError("Nonexistent spring time")


def check_empty():
    blank = (ROOT / "tests/fixtures/empty.html").read_text()
    args = ["1990-01-01"]
    # The dated calendar can be rendered without a second, hidden date field.
    older = PAGE.split('<div class="list-view__item')[0] + "</div></html>"
    with patch.object(cli, "fetch_text", return_value=older):
        doc = cli.lookup([DAY])
        assert doc["results"] == [] and doc["meta"]["coverage_gap"]
    for bad in (blank.replace('value="1990', 'value="1991'),
                blank.replace('value="1990-01-01"', 'value=""'),
                PAGE.replace('<html>', '<html><input class="calendar__hidden-input" name="date" type="hidden" value="1990-01-01">')):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup([DAY if bad.startswith("<html>") else args[0]])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(blank.encode(), "text/html", cli.URL)):
        assert cli.lookup(args)["error"]["code"] == 6
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                blank.encode(), "text/html", cli.URL + "/?date=" + args[0])), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no slots listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    for bad in (blank.replace("</html>", "Failed to load slots</html>"),
                blank.replace('data-view-timeslot-list=""', ""), blank.replace("</html>", "Unavailable</html>"),
                blank.replace("1990", "1991", 1), blank.replace("</html>", "<link rel=next></html>"),
                blank.replace('list="">', 'list="">Changed'), blank.replace("list-view", "unknown")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup(args)["error"]["code"] == 6


def check_credits():
    credit = ('<div class="list-view__meta"><span class="list-view__meta-item t-bold">Presented by</span>'
              '<span class="list-view__meta-item t-alternate">Tāne &amp; <b>Jo</b><i hidden>old</i></span></div>')
    page = PAGE.replace("</h2></a>", "</h2></a>" + credit, 1)
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        first, second, third = cli.lookup([DAY])["results"]
        assert first["presenter"] == "Tāne & Jo" and second["presenter"] is third["presenter"] is None
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([DAY]) == 0
        assert "Presented by Tāne & Jo" in out.getvalue()
        for changed in (credit.replace("Presented by", "Produced by"), credit.replace("<div", "<div hidden")):
            fetch.return_value = page.replace(credit, changed)
            assert cli.lookup([DAY])["results"][0]["presenter"] is None
        # A dangling label must not pick up a value from a different metadata block.
        split = credit.replace("</span><span", '</span></div><div class="list-view__meta"><span')
        fetch.return_value = page.replace(credit, split)
        assert cli.lookup([DAY])["results"][0]["presenter"] is None
        extra = '<div class="list-view__meta"><span class="list-view__meta-item">Replay</span></div>'
        fetch.return_value = page.replace(credit, extra + credit)
        assert cli.lookup([DAY])["results"][0]["presenter"] == "Tāne & Jo"
        fetch.return_value = page.replace(credit, credit + credit.replace("Tāne", "Other"))
        assert cli.lookup([DAY])["results"][0]["presenter"] is None
        fetch.return_value = page.replace("T12:00:00+11", "T12:00:00+10")
        doc = cli.lookup([DAY])
        assert doc["meta"]["skipped"] == ["Slot 2"]
        assert doc["meta"]["skipped_titles"] == {"Slot 2": "On The Blower"}
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([DAY]) == 0
        assert "Slot 2 (On The Blower)" in out.getvalue()


if __name__ == "__main__":
    check_credits()
    check_empty()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
