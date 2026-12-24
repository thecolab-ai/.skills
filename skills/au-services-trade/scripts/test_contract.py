#!/usr/bin/env python3
"""Exercise the XLSX reader against trimmed ABS headers and synthetic estimates."""
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = SAMPLE["index"]


def fixture(change=None):
    strings = []

    def sheet(rows):
        xml = "<worksheet><sheetData>"
        for n, row in rows.items():
            xml += f'<row r="{n}">'
            for col, value in row.items():
                kind = "n"
                if isinstance(value, str):
                    kind, value = "s", len(strings)
                    strings.append(row[col])
                xml += f'<c r="{col}{n}" t="{kind}"><v>{value}</v></c>'
            xml += "</row>"
        return xml + "</sheetData></worksheet>"

    index = {2: {"A": SAMPLE["title"]}, 3: {"A": SAMPLE["release"]}}
    tables = [index]
    years = dict(zip([*"BCDEFGHIJKLMNOPQRSTUVWXYZ", "AA"], range(2000, 2026)))
    for i, service in enumerate(SAMPLE["services"], 1):
        title = f"International Trade in Services, Credits, Calendar Year by Country and Service, $m - {service}"
        index[i+6] = {"C": title}
        data = {2: index[2], 4: {"A": f"Table 5.{i} {title}"}, 6: {"A": service},
                7: {"A": "Countries", **years}, 8: {"A": "Canada", **dict.fromkeys(years, 0)},
                27: {"A": SAMPLE["country"], **dict.fromkeys(years, 1)}}
        if i == 4:
            data[27].update(zip(("Z", "AA"), SAMPLE["travel"]))
        if i == 5:
            data[27]["AA"] = "np"
        data.update({n: {"A": t} for n, t in enumerate(SAMPLE["notes"], 60)})
        tables.append(data)
    if change:
        change(tables)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        sheets, rels = "", ""
        for i, t in enumerate(tables):
            name = f"Table 5.{i}" if i else "Contents"
            sheets += f'<sheet name="{name}" r:id="s{i}"/>'
            rels += f'<Relationship Id="s{i}" Target="worksheets/sheet{i}.xml"/>'
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet(t))
        z.writestr("xl/workbook.xml", '<workbook xmlns:r="rels"><sheets>' + sheets + '</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + rels + "</Relationships>")
        z.writestr("xl/sharedStrings.xml", "<sst>" +
                   "".join("<si><t>" + escape(s) + "</t></si>" for s in strings) + "</sst>")
    return buffer.getvalue()


def checks():
    blob = fixture()
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as page, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(blob, "", "")) as file, \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)

        def query(*args):
            return cli.lookup(["exports", "--json", *args])

        doc = query()
        assert len(doc["results"]) == doc["meta"]["total"] == 26 and not doc["meta"]["partial"]
        assert doc["meta"]["latest_data"] == "2025" and not doc["meta"]["stale"]
        assert doc["results"][0]["aud_million"] == 0
        assert doc["results"][9]["marker"] == "np" and doc["results"][9]["aud_million"] is None
        for y, v in enumerate(SAMPLE["travel"], 2024):
            travel = query("--year", str(y), "--country", "new zealand", "--service", "TRAVEL")
            assert travel["results"][0]["aud_million"] == v and travel["meta"]["matched"] == 1
        for args in [("--year", "1999"), ("--year", "2026"), ("--service", " "), ("--country", "nonsense")]:
            assert query(*args)["error"]["code"] == 2
        clock.now.return_value = datetime(2028, 1, 1)
        assert query()["meta"]["stale"]
        for page.return_value in (PAGE[:-7], PAGE + '<a rel="next">', PAGE.replace("credits", "debits"),
                                  PAGE.replace("30/04/2026", "30/04/2025")):
            assert query()["error"]["code"] == 6
        page.return_value = PAGE
        for bad in (b"partial", fixture(lambda t: t.pop()), fixture(lambda t: t[2][7].update(Z=2000)),
                    fixture(lambda t: t[4][4].update(A="wrong unit"))):
            file.return_value = (bad, "", "")
            assert query()["error"]["code"] == 6
        for edit in [lambda t: t[4].pop(27), lambda t: t[4][27].update(AA="bad"),
                     lambda t: t[4][27].pop("AA"), lambda t: t[4][27].pop("A")]:
            file.return_value = (fixture(edit), "", "")
            doc = query()
            assert doc["meta"]["partial"] and len(doc["results"]) == 25
            assert doc["meta"]["skipped"][0]["row"] == 27
            assert query("--country", "New Zealand", "--service", "travel")["error"]["code"] == 6
        file.return_value = (fixture(lambda t: t[2][27].update(A="Canada")), "", "")
        assert query()["meta"]["skipped_count"] == 2
        for error, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                            (cli.nzfetch.RateLimited("429", retry_after="20"), 4)]:
            file.side_effect = error
            e = query()["error"]
            assert e["code"] == code
            if error.retry_after:
                assert e["retry_after"] == "20"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
