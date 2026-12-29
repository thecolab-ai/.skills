#!/usr/bin/env python3
"""Offline programme tests."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill
from smoke_test import LIST, SHOW, fixtures


def check_show_information():
    import cli
    from unittest.mock import patch

    page = LIST.replace('<div class="showdate">', '<div class="playwright">Māia’s Summer–Night</div>'
                        '<div class="showdate">', 1)
    with patch.object(cli, "fetch_text", return_value=page):
        assert cli.lookup(["--title", "Maias summer-night"])["results"][0]["show"] == "example"
    extra = ('<p>Two indoor matinées are planned.</p><p>In bad weather the show is moved inside.</p>'
             '<div class="greybox notop nobot"><h2>SHOW INFORMATION</h2>'
             '<p><strong>Runtime</strong><br />90 min<br>including interval</p>'
             '<p><strong>Age Recommendation</strong><br />Ages 10 &amp; over</p></div>')
    detail = SHOW.replace("Example Room", "Outdoor Stage").replace("</main>", extra + "</main>")
    with patch.object(cli, "fetch_text", side_effect=[page, detail]), patch.object(cli.time, "sleep"):
        row, = cli.lookup(["--show", "example"])["results"]
        assert row["runtime"] == "90 min including interval" and row["age_recommendation"] == "Ages 10 & over"
        assert any("indoor performances" in w for w in row["warnings"])
        assert any("weather" in w for w in row["warnings"])
    with patch.object(cli, "fetch_text", side_effect=[page, detail.replace("90 min", "<del>90 min</del>")]), \
            patch.object(cli.time, "sleep"):
        row, = cli.lookup(["--show", "example"])["results"]
        assert row["runtime"] is None and any("Runtime" in w for w in row["warnings"])
    hidden = detail.replace("<p><strong>Runtime", "<p hidden><strong>Runtime")
    with patch.object(cli, "fetch_text", side_effect=[page, hidden]), patch.object(cli.time, "sleep"):
        row, = cli.lookup(["--show", "example"])["results"]
        assert row["runtime"] is None and any("Runtime" in w for w in row["warnings"])
        assert row["age_recommendation"] == "Ages 10 & over"
    with patch.object(cli, "fetch_text", side_effect=[page, detail.replace(extra, "<template>" + extra + "</template>")]), \
            patch.object(cli.time, "sleep"):
        row, = cli.lookup(["--show", "example"])["results"]
        assert row["runtime"] is row["age_recommendation"] is None
        assert not any("indoor" in w for w in row["warnings"])


def check_detail_rows():
    import cli
    from unittest.mock import patch

    note = "<p><strong>Workshop for adults (18+)</strong></p>"
    detail = SHOW.replace("Mar 4", "Mar 31").replace("</main>", note + "</main>")
    detail = detail.replace("<tr>", "<tr><td>Student</td><td>?</td></tr><tr>", 1)
    with patch.object(cli, "fetch_text", side_effect=[LIST, detail]), patch.object(cli.time, "sleep"):
        data = cli.lookup(["--show", "example"])
    row, = data["results"]
    assert row["dates_and_times"] == ["Sun, Mar 3 - 7:30pm"]
    assert "Adult $12.00" in row["prices_and_fees"] and "?" not in str(row["prices_and_fees"])
    assert row["workshop_age_notes"] == ["Workshop for adults (18+)"]
    meta = data["meta"]
    assert meta["listed"] == meta["skipped_count"] == 2 and meta["partial"]
    assert "Mar 31" in meta["skipped"][0] and "Student" in meta["skipped"][1]


def check_empty_listing():
    import re
    from unittest.mock import patch
    import cli

    sample = (Path(__file__).parents[1] / "tests/fixtures/programme.html").read_text()
    empty = re.sub(r"<article.*?</article>", "", sample, flags=re.S)
    with patch.object(cli, "fetch_text", return_value='<link rel="alternate next" href="/more">' + sample):
        assert cli.lookup([])["error"]["code"] == 6
    for page in (empty, sample.replace("<article", "<other"), sample.replace("3-13", "3-33", 1),
                 empty.replace("</div>", "unavailable</div>")):
        with patch.object(cli, "fetch_text", return_value=page):
            assert cli.lookup(["--title", "company"])["error"]["code"] == 6


def check_redirects():
    import cli
    from unittest.mock import patch

    url = cli.BASE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/"))
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.BASE + "past-shows/")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_detail_rows()
    check_show_information()
    check_redirects()
    check_empty_listing()
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    report["checks"].append("programme_and_prices")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
