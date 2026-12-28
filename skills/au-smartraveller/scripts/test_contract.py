#!/usr/bin/env python3
"""Exercise the API and directory cross-check offline."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = """<table class="views-table views-view-table cols-4">
<thead><tr><th>Destination</th><th>Region</th><th>Overall Advice Level</th><th>Updated</th></tr></thead>
<tbody><tr><td><a href="/destinations/pacific/sample-islands">Sample Islands</a></td><td>Pacific</td>
<td>Exercise normal safety precautions</td><td><time>03 Dec 2026</time></td></tr>
<tr><td><a href="/destinations/asia/example">Example &amp; Co</a></td><td>Asia</td>
<td>Do not travel</td><td><time>03 Dec 2026</time></td></tr>
<tr><td><a href="/destinations/no-travel-advice">No travel advice</a></td><td></td>
<td></td><td><time>07 Oct 2026</time></td></tr></tbody></table></html>"""


def checks():
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as feed, \
            patch.object(cli, "fetch_text") as directory:
        clock.now.return_value = datetime(2026, 12, 23)

        def query(name="sample", doc=DATA, page=PAGE, flags=()):
            feed.return_value = doc
            directory.return_value = page
            return cli.lookup([name, "--json", *flags])

        import re
        blank = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
        empty = query(doc=[], page=blank)
        assert empty["results"] == [] and empty["error"]["code"] == 6
        assert query(doc=[])["error"]["code"] == 6
        data = query()
        assert data["meta"]["verified"] == 2 and not data["meta"]["partial"]
        assert data["meta"]["latest_data"] == "2026-12-03" and data["meta"]["total"] == 3
        assert data["results"][0]["latest_update"] == "Example 'notice'."
        assert "Do not travel" in data["results"][0]["advice_levels"]
        second = query("EXAMPLE & Co")["results"][0]
        assert second["updated"] == "2026-12-03" and "2026-12-15" in second["api_changed"]
        for name in ("", "No travel advice", "Other"):
            assert query(name)["error"]["code"] == 2
        # A short country name must never fall back to letters inside an unrelated name.
        trap = dict(DATA[1], title="Tanzania")
        page = PAGE.replace("Example &amp; Co", "Tanzania")
        assert query("NZ", [DATA[0], trap], page)["error"]["code"] == 2
        previous = query("nz", [DATA[0], trap], page, ("--substring",))
        assert [r["destination"] for r in previous["results"]] == ["Tanzania"]
        for alias, name in (("NZ", "New Zealand"), ("N.Z.", "New Zealand"),
                            ("N. Z.", "New Zealand"),
                            ("U.S.", "United States of America"), ("USA", "United States of America"),
                            ("UK", "United Kingdom"), ("PNG", "Papua New Guinea"),
                            ("UAE", "United Arab Emirates"), ("Turkey", "Türkiye")):
            doc = [dict(DATA[0], title=name), trap]
            renamed = page.replace("Sample Islands", name)
            assert [r["destination"] for r in query(alias, doc, renamed)["results"]] == [name]
        assert query("‘Sāmple–Islands’")["results"] == data["results"]
        broken = PAGE.replace("<tbody><tr>", "<tbody><tr hidden>")
        assert query("example", page=broken)["meta"]["skipped"][0]["destination"] == "Sample Islands"
        for change in (dict(field_region="Europe"), dict(field_overall_advice_level="Do not travel"),
                       dict(field_advice_levels="Exercise normal safety precautions"),
                       dict(field_last_update=""), dict(changed="Wed, 2026-12-03 10:30")):
            doc = [dict(DATA[0], **change), *DATA[1:]]
            assert query(doc=doc)["error"]["code"] == 6
            assert query("example", doc)["meta"]["skipped_count"] == 1
        for raw in [DATA[1:], [None, *DATA[1:]], [DATA[0], *DATA]]:
            assert query(doc=raw)["error"]["code"] == 6
            assert query("example", raw)["meta"]["partial"]
        for broken in (PAGE.replace("<tbody><tr>", "<tbody><tr hidden>"),
                       PAGE.replace("03 Dec", "31 Dec", 1), PAGE.replace("Pacific", "Africa")):
            assert query(page=broken)["error"]["code"] == 6
            assert query("example", page=broken)["meta"]["partial"]
        for bad in [PAGE[:-7], PAGE + '<a rel="next">', PAGE.replace("Updated", "Changed"),
                    PAGE.replace("</html>", '<a href="?page=2" rel = "nofollow Next">More</a></html>')]:
            assert query(page=bad)["error"]["code"] == 6
        clock.now.return_value = datetime(2027, 5, 1)
        assert query()["results"][0]["older_than_90_days"]
        for failure, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                              (cli.nzfetch.RateLimited("429", retry_after="25"), 4)]:
            directory.side_effect = failure
            error = query()["error"]
            assert error["code"] == code
            if failure.retry_after:
                assert error["retry_after"] == "25"


def check_redirects():
    url = cli.DIRECTORY
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", alternate)):
        assert cli.fetch_text(url) == "page"
    for final in (url + "archive", url + "?page=2"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", final)):
            try:
                cli.fetch_text(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different listing")


if __name__ == "__main__":
    check_redirects()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
