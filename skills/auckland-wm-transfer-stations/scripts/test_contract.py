#!/usr/bin/env python3
"""Offline contract and schedule tests."""
import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill
from smoke_test import fixtures


def check_station_names_and_details():
    import cli
    from smoke_test import SAMPLE
    from unittest.mock import patch

    for key, name in (("north-shore", "North–Shore"), ("papakura", "Papakura"),
                      ("papakura", "Papakura recycle & transfer station"),
                      ("north-shore", "North Shore Refuse and Recycling Transfer Station"),
                      ("east-tamaki", "‘East Tāmaki’"), ("east-tamaki", "East Tamaki Transfer Station"),
                      ("east-tamaki", "East Tamaki Refuse Transfer Station")):
        slug, title = cli.STATIONS[key]
        page = SAMPLE.replace("East Tamaki Transfer Station", title).replace("No hazardous", "Exclusions: No hazardous")
        with patch.object(cli, "fetch_text", return_value=page) as fetch:
            doc = cli.lookup([name])
            fetch.assert_called_once_with(cli.INDEX + slug + "-transfer-station/")
            assert doc["results"][0]["station"] == title

    details = ('<tr><td><strong>Address:</strong> <a href="/">42 Example Rd</a></td></tr>'
               '<tr><td><del>Old phone</del></td></tr><tr><td>Phone line may be busy</td></tr>')
    page = SAMPLE.replace("Site Details</td></tr>", "Transfer station details</td></tr>" + details)
    page = page.replace("25 Dec: <strong>Closed</strong>", "<del>Closed</del>")
    with patch.object(cli, "fetch_text", return_value=page):
        doc = cli.lookup(["east-tamaki"])
    row, = doc["results"]
    assert row["site_details"] == ["Address: 42 Example Rd", "Phone line may be busy"]
    assert not row["notices"] and len(row["fees"]) == 5
    assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 2
    assert doc["meta"]["skipped"] == ["Site details: Old phone", "Notice: Public Holiday Opening Hours"]
    with patch.object(cli, "lookup", return_value=doc), redirect_stdout(StringIO()) as out:
        assert cli.main(["east-tamaki"]) == 0
    assert "Address: 42 Example Rd" in out.getvalue()
    with patch.object(cli, "fetch_text", return_value=page.replace("Transfer station details", "Transfer Station Details")):
        assert cli.lookup(["east-tamaki"])["results"] == [row]


def check_redirects():
    import cli
    from unittest.mock import patch
    url = cli.INDEX + "east-tamaki-transfer-station/"
    canonical = url.removesuffix("/")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", canonical)) as response:
        assert cli.fetch_text(url) == "page"
        response.return_value = (b"page", "text/html", url.removesuffix("/") + "/maintenance")
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a different page")


if __name__ == "__main__":
    check_redirects()
    check_station_names_and_details()
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    report["checks"].append("station_schedule")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
