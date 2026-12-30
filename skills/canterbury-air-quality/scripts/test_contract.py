#!/usr/bin/env python3
"""Check repository contracts and run the offline air quality fixtures."""
import json
from unittest.mock import patch
from pathlib import Path

import cli
from smoke_test import SAMPLE, fixtures
from contract_test import audit_skill


def location_checks():
    page = SAMPLE.read_text().replace("Example", "St Albans EP")
    for bad in (page.replace('>12.5</td>', '><a href="?page=2" rel="next">12.5</a></td>'),
                page.replace('class="align-center">15', 'rowspan="2">15')):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=page):
        site, = cli.lookup(["--location", "Christchurch – St. Albans"])["results"]
        assert site["location"] == "Christchurch - St Albans EP" and site["pm10_ug_m3"] == 12.5
    for malformed in (page.replace("<th><a", "<td><a").replace("</a></th>", "</a></td>"),
                      page.replace('class="align-center">12.5', 'colspan="2">12.5')):
        with patch.object(cli, "fetch_text", return_value=malformed):
            data = cli.lookup([])
            assert [r["kind"] for r in data["results"]] == ["airshed"]
            assert data["meta"]["skipped_count"] == 1 and data["meta"]["partial"]
            assert cli.lookup(["--location", "St Albans"])["error"]["code"] == 6
    for bad, label in (("sitedetails/123", "Christchurch - St Albans EP"),
                       ('<td class="align-center">12.5</td>', "Christchurch - St Albans EP"),
                       ('<th><a href="/data/air-quality-data/sitedetails/123">'
                        'Christchurch - St Albans EP</a></th>', "row 2"),
                       ("Christchurch - St Albans EP", "row 2")):
        with patch.object(cli, "fetch_text", return_value=page.replace(bad, "")):
            data = cli.lookup([])
            group, = data["results"]
            assert group["kind"] == "airshed" and group["pm10_ug_m3"] == 15
            meta = data["meta"]
            assert meta["partial"] and not meta["paging_complete"] and meta["total"] == 2
            assert meta["skipped_count"] == 1 and meta["skipped"] == [label] and label in meta["note"]
            assert cli.lookup(["--location", "St Albans"])["error"]["code"] == 6


def check_redirects():
    url = cli.TABLE
    args = []
    body = SAMPLE.read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "text/html", url + "/"
        assert "error" not in cli.lookup(args)
        for final in (url.rsplit("/", 1)[0], url + "?page=2"):
            fetch.return_value = body, "text/html", final
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    location_checks()
    check_redirects()
    from smoke_test import datetime
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_text", return_value=SAMPLE.read_text()):
        clock.now.return_value = datetime(2026, 1, 2, tzinfo=cli.NZ)
        historical = cli.lookup([])
        assert historical["results"] and "predate yesterday" in historical["meta"]["note"]
    import re
    page = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", SAMPLE.read_text(), flags=re.S)
    paged = SAMPLE.read_text().replace("</table>", '</table><a rel="next" href="?page=2">Next</a>')
    for bad in (page, paged, SAMPLE.read_text().replace("<table ", '<link rel="next" href="?page=2"/><table ')):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup([])["error"]["code"] == 6
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("particle readings, event counts and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
