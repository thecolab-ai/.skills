#!/usr/bin/env python3
"""Offline command and source contracts."""
from unittest.mock import patch
import cli
import json
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from smoke_test import INDEX, URLS, PAGE, invoke, check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    empty = URLS.split("<url>")[0] + "</urlset>"
    for bad in (empty, empty.replace("</urlset>", "Error</urlset>")):
        with patch.object(cli, "fetch", side_effect=[INDEX, bad]):
            assert invoke("list")[0] == 6


def check_redirects():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        url = cli.LISTINGS + "example-park"
        fetch.return_value = PAGE.encode(), "text/html", url
        assert invoke("get", "example-park")[0] == 0
        fetch.return_value = PAGE.encode(), "text/html", cli.LISTINGS + "different/"
        assert invoke("get", "example-park")[0] == 6
        fetch.side_effect = [(INDEX.encode(), "text/xml", cli.INDEX),
                             (URLS.encode(), "text/xml", cli.MAP + "?page=2")]
        assert invoke("list")[0] == 6


def check_listings():
    urls = URLS.replace("glentanner-park", "example-top10").replace("kurow-holiday-park", "other-top-10")
    for term in ("TOP10", "Top–10", "‘Tōp 10’"):
        with patch.object(cli, "fetch", side_effect=[INDEX, urls]):
            assert invoke("list", term)[1]["meta"]["returned"] == 2
    for bad in (URLS.replace("</lastmod>", "</lastmod><lastmod>unknown</lastmod>", 1),
                URLS.replace("2026-", "2999-", 1), URLS.replace("<loc>", "<lost>", 1).replace("</loc>", "</lost>", 1),
                URLS.replace("glentanner-park", "bad/slug")):
        with patch.object(cli, "fetch", side_effect=[INDEX, bad] * 2):
            code, data = invoke("list")
            assert code == 0 and data["results"][0]["slug"] == "kurow-holiday-park"
            m = data["meta"]
            assert m["partial"] and m["total"] == 2 and m["returned"] == m["skipped_count"] == 1
            assert m["skipped"][0]["position"] == 1 and m["skipped"][0]["reason"]
            assert invoke("list", "glentanner")[0] == 6
    for tag in ("del", "s"):
        withdrawn = PAGE.replace("From $12.50/night", f"<{tag}>From $12.50/night</{tag}>")
        with patch.object(cli, "fetch", return_value=withdrawn):
            assert invoke("get", "example-park")[1]["results"][0]["advertised_from"] is None
    hours = ('<div class="details-gadget-hours box"><p class="time"></p>'
             '<p class="hours"><strong>Open Hours:</strong> 8am &amp; by arrangement</p></div>')
    for block, expected in ((hours, "8am & by arrangement"), ("", None),
                            (hours.replace("8am &amp; by arrangement", "Mon 8am<br>Tue 9am"), "Mon 8am Tue 9am")):
        with patch.object(cli, "fetch", return_value=PAGE.replace("</body>", block + "</body>")):
            assert invoke("get", "example-park")[1]["results"][0]["open_hours"] == expected
    with patch.object(cli, "fetch", side_effect=[INDEX, URLS.replace("glentanner-park", "bad/slug")]), redirect_stdout(StringIO()) as out:
        assert cli.main(["list"]) == 0 and "Skipped listing 1" in out.getvalue()
    with patch.object(cli, "fetch", return_value=PAGE.replace("</body>", hours)), redirect_stdout(StringIO()) as out:
        assert cli.main(["get", "example-park"]) == 0 and "Open hours 8am & by arrangement" in out.getvalue()
    with patch.object(cli, "fetch", return_value=PAGE.replace("</body>", hours.replace("Open Hours:", "Other"))):
        code, result = invoke("get", "example-park")
        assert code == 0 and result["meta"]["partial"] and result["meta"]["skipped"][0]["field"] == "open_hours"
        row, = result["results"]
        assert row["open_hours"] is None and row["feature_count"] == 2 and row["advertised_from"] == "From $12.50/night"


if __name__ == "__main__":
    check_listings()
    check_empty()
    check_redirects()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
