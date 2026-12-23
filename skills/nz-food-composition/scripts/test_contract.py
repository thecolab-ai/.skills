#!/usr/bin/env python3
"""Exercise sparse worksheet parsing without distributing food data."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    rows = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["rows"]
    strings, xml = [], []
    for row, values in rows.items():
        xml.append(f'<row r="{row}">')
        for col, value in values.items():
            kind = ""
            if isinstance(value, str):
                strings.append(f"<si><t>{value}</t></si>")
                value = len(strings) - 1
                kind = ' t="s"'
            xml.append(f'<c r="{col}{row}"{kind}><v>{value}</v></c>')
        xml.append("</row>")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as book:
        book.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        book.writestr("xl/worksheets/sheet1.xml", "<sheetData>" + "".join(xml) + "</sheetData>")
    return stream.getvalue()


def check_fixtures():
    data = fixture()

    def run(*args, code=0, source=data):
        out = io.StringIO()
        response = source if isinstance(source, Exception) else [(source, "", cli.SOURCE)]
        with patch.object(cli, "DIGEST", hashlib.sha256(data).hexdigest()), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(out):
            actual = cli.main([*args, "--json"])
        result = json.loads(out.getvalue())
        assert code == actual, result
        meta = result["meta"]
        assert meta["latest_data"] == "2021" and meta["retrieved_at"].endswith("Z")
        assert meta["source_url"] == cli.SOURCE and meta["licence"] and meta["publisher"]
        if code:
            assert not result["results"] and result["error"]["code"] == code
            return result["error"]
        assert meta["paging_complete"] and meta["partial"] and meta["food_count"] == 3
        assert meta["total"] == len(result["results"])
        return result["results"]

    assert [r["row"] for r in run("search", "Sāmple")] == [2670, 2671]
    assert run("search", "x91")[0]["row"] == 2673
    assert run("food", "2670")[0]["measures"][0]["nutrients"]["Vitamin C (mg)"] == 0
    food = run("food", "2671")[0]
    assert food["food_id"] is None and food["measures"][1]["measure_g"] == 217
    values = food["measures"][0]["nutrients"]
    assert values == {"Water (g)": None, "Energy (kJ)": 10, "Vitamin C (mg)": "trace"}
    assert [m["row"] for m in run("food", "2673")[0]["measures"]] == [2673, 2674, 2675]
    run("food", "2672", code=2)
    run("search", "unknown", code=2)
    run("search", "", code=2)
    for bad in (b"", data[:-1], data.replace(b"sheet1", b"sheet2"), b"new edition"):
        run("search", "sample", code=6, source=bad)
    run("food", "2671", code=4, source=cli.nzfetch.Blocked("challenge"))
    run("food", "2671", code=5, source=cli.nzfetch.FetchError("timeout"))
    limit = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run("food", "2671", code=4, source=limit)["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("workbook_measures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
