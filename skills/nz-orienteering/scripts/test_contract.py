#!/usr/bin/env python3
"""Offline repository and Orienteering NZ contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty_listing():
    import re
    from smoke_test import cli, patch, run

    sample = (Path(__file__).parents[1] / "tests/fixtures/calendar.html").read_text()
    empty = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", sample, flags=re.S)
    for bad in (sample.replace("<tr", "<other"), empty, empty.replace("</tbody>", "unavailable</tbody>"),
                empty.replace("</html>", "<a rel='next'></a></html>")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert run()[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", cli.PAGE + "archive")):
        assert run()[0] == 6


def check_listings():
    from datetime import datetime
    from smoke_test import cli, patch, run

    page = (Path(__file__).parents[1] / "tests/fixtures/calendar.html").read_text()
    with patch.object(cli, "fetch_text") as fetch, patch.object(cli, "datetime", wraps=datetime) as dt:
        dt.now.return_value = datetime(2027, 1, 23)
        for bad in (page.replace("Sun 24", "Sat 24"), page.replace("alt=", "title="),
                    page.replace("<td>TBC</td>", "")):
            fetch.return_value = bad
            code, data = run()
            meta = data["meta"]
            assert code == 0 and meta["skipped_count"] == 1 and meta["listed"] == 2
            assert meta["skipped"] == ["Central Champs 2027 - Taranaki"]
            assert data["results"][0]["name"] == "Riverhead Forest Orienteering"
            assert run("--search", "Taranaki")[0] == 6
        fetch.return_value = page.replace("Foot", "MTB")
        for term in ("MTBO", "mountain–bike"):
            assert run("--type", term)[1]["results"][0]["types"][0] == "MTB"
        row = page[page.index("<tr><td"):page.index("</tr>", page.index("<tr><td")) + 5]
        fetch.return_value = page.replace(row, row + row.replace("central-champs", "second-link"))
        code, data = run("--search", "Taranaki")
        assert code == 0 and len(data["results"]) == 2 and "distinct links" in data["meta"]["warning"]
        fetch.return_value = page.replace(row, row + row)
        assert run()[0] == 6
        fetch.return_value = page.replace(row, row + row.replace("Sun 24", "Sat 24"))
        assert run()[0] == 6
        fetch.return_value = page.replace("<html>", '<html><link rel=next href="?page=2">')
        assert run()[0] == 6
        related = f'<td><a href="{cli.PAGE}riverhead-forest-orienteering/">TBC</a></td>'
        fetch.return_value = page.replace("<td>TBC</td>", related)
        assert run()[1]["meta"]["returned"] == 2
        for label in ("MTBO", "Mountain Bike"):
            fetch.return_value = page.replace("Foot", label)
            code, data = run("--type", label)
            assert code == 0 and data["results"][0]["types"][0] == label
        fetch.return_value = page.replace("alt='Foot'", "alt='  '")
        assert run()[1]["meta"]["skipped_count"] == 1


if __name__ == "__main__":
    check_listings()
    check_empty_listing()
    from smoke_test import Path, cli, patch, run
    from datetime import datetime
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    with patch.object(cli, "fetch_text", return_value=sample), patch.object(cli, "datetime", wraps=datetime) as dt:
        dt.now.return_value = datetime(2027, 3, 8)
        code, data = run()
        assert code == 2 and "only past dates" in data["error"]["message"]
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
