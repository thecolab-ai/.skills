#!/usr/bin/env python3
"""Exercise offline workbook cases and the latest BITRE release."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import cli


def workbook(changes):
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    stream = io.BytesIO()
    strings = ET.Element("sst")
    with ZipFile(stream, "w") as archive:
        for index, values in sample.items():
            root = ET.Element("worksheet")
            data = ET.SubElement(root, "sheetData")
            for key, value in values.items():
                value = changes.get(index + "/" + key, value)
                if value is None:
                    continue
                cell = ET.SubElement(ET.SubElement(data, "row"), "c", r=key)
                if value == "#N/A":
                    cell.set("t", "e")
                elif not value.isdigit():
                    cell.set("t", "s")
                    ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                    value = str(len(strings) - 1)
                ET.SubElement(cell, "v").text = value
            archive.writestr(f"xl/worksheets/sheet{index}.xml", ET.tostring(root))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
    return stream.getvalue()


def exercise_fixtures():
    index = '<a href="/resource/roads-vehicles/road-vehicles-australia-january-2026"></a></html>'
    page = '<a href="https://www.bitre.gov.au/sites/default/files/documents/bitre-road-vehicles-australia-january-2026.xlsx"></a></html>'

    def run(code=0, flags="au", changes=None, pages=None, error=None, year=2026, body=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_text", side_effect=error or pages or [index, page]), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(body or workbook(changes or {}), "", "")):
            clock.now.return_value = datetime(year, 12, 23, tzinfo=timezone.utc)
            assert cli.main([*flags.split(), "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith("https://www.bitre.gov.au/")
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
        return data

    data = run()
    assert data["meta"]["latest_data"] == "2026-01-31" and data["meta"]["publication_date"] == "2026-10-12"
    assert not data["meta"]["partial"] and len(data["results"]) == 19
    assert data["results"][0]["vehicles"] == 16387610 and data["results"][10]["vehicles"] == 22771150
    assert data["results"][14] == dict(category="BEV / FCEV", vehicles=368307, table=5)
    assert run(changes={"6/I46": "0"})["results"][-2]["vehicles"] == 0
    for changes in ({"2/K13": None}, {"2/K13": "#N/A"}, {"2/C10": "changed"}, {"2/B13": "2023"}):
        m = run(changes=changes)["meta"]
        assert m["partial"] and m["returned"] == 18 and "Passenger vehicles" in m["skipped"][0]
    assert run(changes={"6/F46": "#N/A"})["meta"]["skipped_count"] == 1
    run(2, "abc")
    run(2, "nsw --year 1990")
    run(6, year=2028)
    run(6, year=2025)
    run(6, pages=[index.replace("</html>", '<a rel="next"></a></html>')])
    run(6, pages=[index, "</html>"])
    run(6, body=b"truncated")
    for changes in ({"6/B49": None}, {"2/K9": "(thousands)"}, {"6/F9": "Electric"}, {"6/B4": "changed"}):
        run(6, changes=changes)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after=30))["error"]["retry_after"] == 30


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(region="au", year=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        m = data["meta"]
        assert m["returned"] + m["skipped_count"] == m["total"]
        print("[PASS]", m["latest_data"], m["returned"], "estimates, skipped", m["skipped_count"])
