#!/usr/bin/env python3
"""Exercise the TfNSW bike parking workbook and a live lookup."""
import argparse
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli


def workbook(rows):
    buf, strings, lines = io.BytesIO(), [], []
    for i, row in enumerate(rows, 1):
        cells = []
        for key, value in row.items():
            ref = f"{key}{i}"
            if i > 1 and key in "GHIJKLM" and value != "TBA":
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f"<si><t>{escape(value)}</t></si>")
        lines.append("<row>" + "".join(cells) + "</row>")
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheet name="Bike Parking Summary" r:id="rId2"/></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId2" Target="worksheets/sheet2.xml"/></rels>')
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        z.writestr("xl/worksheets/sheet2.xml", f'<sheet><dimension ref="A1:M{len(rows)}"/><sheetData>'
                   + "".join(lines) + "</sheetData></sheet>")
    return buf.getvalue()


def exercise_fixtures(extra_checks=None):
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def run(code, *args, data=rows, error=None, size=None, today=datetime(2026, 12, 23),
            catalogue=cli.CATALOGUE, download=None, resource_id=cli.RID):
        body = workbook(data)
        package = "c2dd41ef-e4d1-4c98-8e8f-d6c493360e5f"
        item = dict(id=cli.RID, name="Bike Sheds and Lockers", format="XLSX", description="Updated October 2026",
                    url=f"https://{cli.HOST}/data/dataset/{package}/resource/{resource_id}/download/summary.xlsx",
                    size=size or len(body),
                    last_modified="2026-12-21T02:07:06.119079")
        info = dict(success=True, result=dict(name="bike-parking", id=package, resources=[item]))
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=error or [
                    (json.dumps(info).encode(), "application/json", catalogue),
                    (body, "", download or item["url"])]):
            clock.now.return_value = today
            assert cli.main([*args] + ([] if "--format" in args else ["--json"])) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    if extra_checks:
        extra_checks(run, rows)
    data = run(0, "--search", "blacktown", "--limit", "1")
    assert data["meta"]["matched"] == 3 and data["meta"]["truncated"] and data["meta"]["latest_data"] == "2026-10"
    assert data["results"][0]["shed_spaces"] == 32
    point, = run(0, "--search", "Mary", "--format", "geojson")["features"]
    assert point["geometry"] is None and point["properties"]["shed_spaces"] is None
    lockers = run(0, "--bbox", "150.9,-33.78,150.91,-33.76", "--type", "locker", "--format", "json")
    assert [r["lockers"] for r in lockers["results"]] == [4, 12]
    assert run(0, data=[rows[0], dict(rows[-1], G="0")])["results"][0]["lockers"] == 0
    run(2, "--search", "missing")
    run(2, "--type", "bad", "--format", "json")
    run(2, "--bbox", "1,2,nan,4")
    for bad in ([], [{}, *rows[1:]], [rows[0], dict(rows[1], H="31")], [rows[0], dict(rows[1], L="nan")]):
        run(6, data=bad)
    run(6, data=rows[:1])
    run(6, resource_id=cli.RID.replace("63464371", "63464372"))
    run(6, catalogue=cli.CATALOGUE.split("?")[0])
    run(6, download=cli.CATALOGUE)
    run(6, size=1)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    run(6, error=cli.nzfetch.UnexpectedReply("HTTP 404"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    return run(0, today=datetime(2027, 6, 1))


if __name__ == "__main__":
    exercise_fixtures()
    try:
        args = argparse.Namespace(search="Woy Woy", type="locker", interchange=None, limit=10, bbox=None, format="json")
        result = cli.lookup(args)
    except cli.nzfetch.UnexpectedReply as exc:
        print("[FAIL]", exc)
        raise SystemExit(6)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert all(r["parking_type"] == "Bike Locker" for r in result["results"])
        print("[PASS] Woy Woy locker listings", result["meta"]["matched"])
