#!/usr/bin/env python3
"""Check pricing columns, source age and error envelopes offline."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import LINES, PAGE, call, fixture
from contract_test import audit_skill


def reply(page, final=cli.URL):
    return page.encode(), "text/html", final


def check_walks():
    from contextlib import redirect_stdout
    from io import StringIO

    slide = ('<div class="parking-slide swiper-slide"><h3 class="parking-slide__title">'
             'Saver Car Park</h3><ul class="parking-perks"><li><span>6 minute walk</span></li>'
             '<li><span>500 metres from terminal</span></li></ul></div>')
    other = (slide.replace("Saver", "Valet").replace("6 minute", "2–3 minute")
             .replace("500 metres", "100-150 metres"))

    def page(options):
        return reply(PAGE.replace("<html>", "<html>" + options))

    with patch.object(cli.nzfetch, "fetch_bytes", return_value=page(slide + other)) as fetch:
        for query in ("Saver Car Park", "‘Sāver’ carpark", "saver parking"):
            code, data = call("--park", query)
            assert not code and len(data["results"]) == 1
            saver = data["results"][0]
            assert saver["walk_time"] == "6 minute walk" and saver["terminal_distance"] == "500 metres from terminal"
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["--park", "Valet"]) == 0
        assert "2–3 minute walk" in out.getvalue() and "100-150 metres from terminal" in out.getvalue()
        # A nearby list outside the slide and commented-out HTML aren't evidence.
        outside = slide.replace("<ul ", "</div><div><ul ")
        for damaged in (outside, f"<!--{slide}-->", "", slide * 2, slide.replace("6 minute walk", "unknown")):
            fetch.return_value = page(damaged + other)
            code, data = call("--park", "Saver")
            assert not code and data["results"][0]["walk_time"] is None
            assert data["results"][0]["rates"] == saver["rates"]
            assert "Saver" in data["meta"]["warnings"][-1]


def checks():
    fixture()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(PAGE)) as fetch:
        assert call("--park", " ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = reply(PAGE, cli.URL + "other/")
        assert call()[0] == 6
        fetch.return_value = reply(PAGE, cli.URL.rstrip("/"))
        assert call()[0] == 0
        assert call("--park", "absent")[0] == 2
        assert call("--park", " SaVe ")[1]["meta"]["returned"] == 1
        for bad in ("", "Service unavailable", PAGE[:-8], PAGE + '<a rel="next">', PAGE.replace("Duration of stay", "Time"),
                    PAGE.replace("</html>", "<a rel = 'next' href='more'>Next</a></html>"),
                    PAGE.replace("</html>", "<a rel='nofollow next' href='more'>Next</a></html>"),
                    PAGE.replace("2026-", "2099-"), PAGE.replace("Saver", "Valet"),
                    PAGE.replace('column-2', 'column-4', 1), PAGE.replace("</tr>", "", 1)):
            fetch.return_value = reply(bad)
            assert call()[0] == 6
        fetch.return_value = reply(PAGE.replace("2026-", "2001-"))
        assert "stale" in call()[1]["meta"]["warnings"][-1]
        for damaged in (PAGE.replace(LINES[3], ""), PAGE.replace(LINES[4], ""),
                        PAGE.replace('<td class="column-2">$47</td>', "", 1),
                        PAGE.replace("$5", "<del>$5</del>")):
            fetch.return_value = reply(damaged)
            code, data = call()
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert all(r["price"] != "FREE" for r in data["results"][0]["rates"])
        fetch.return_value = reply(PAGE.replace("$5", ""))
        code, data = call()
        assert not code and "Saver" in data["meta"]["skipped"][0]
        assert [len(r["rates"]) for r in data["results"]] == [3, 2]
        for damaged, duration, count in (
                (PAGE.replace("15-30 mins", "0-15 mins"), "0-15 mins", 1),
                (PAGE.replace(LINES[3], LINES[3] * 2), "15-30 mins", 2)):
            fetch.return_value = reply(damaged)
            code, data = call("--park", "saver")
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
            assert all(duration in issue for issue in data["meta"]["skipped"])
            rates = data["results"][0]["rates"]
            assert len(rates) == count and all(r["duration"] != duration for r in rates)
        for dash in ("–", "&#8211;"):
            fetch.return_value = reply(PAGE.replace("15-30 mins", f"0{dash}15 mins"))
            code, data = call("--park", "saver")
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
            assert [r["price"] for r in data["results"][0]["rates"]] == ["$16"]
        fetch.return_value = reply(PAGE.replace("15-30 mins", "15–30 mins"))
        assert call()[1]["results"][0]["rates"][1]["duration"] == "15–30 mins"
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        assert call()[1]["error"]["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert call()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert call()[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 1, tzinfo=timezone.utc)
        check_walks()
        checks()
    report["checks"].append("parking_prices")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
