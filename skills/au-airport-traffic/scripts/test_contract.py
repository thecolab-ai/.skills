#!/usr/bin/env python3
"""Offline monthly release, workbook alignment and failure cases."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from smoke_test import fixture
from contract_test import audit_skill


def workbook(data, size=21, period="January 2009", changed=False):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", "<sst><si><t>All Australian Airports</t></si></sst>")
        for sheet in (1, 4):
            rows = [{"A": "REPORT PERIOD: January 2009 to " + period},
                    {"A": "Regular Public Transport (RPT) operations only"}, {}]
            if sheet == 1:
                rows.append({})
            rows.extend([{"D": "DOMESTIC and REGIONAL AIRLINES", "G": "INTERNATIONAL AIRLINES",
                          "J": "TOTAL PASSENGERS" if sheet == 1 else "TOTAL MOVEMENTS"},
                         dict.fromkeys("DGJ", "Revenue Passengers" if sheet == 1 else "Aircraft Movements"),
                         dict(zip("ABCDEFGHIJKL", data["columns"]))])
            for i in range(size):
                name = 0 if i == 0 else f"Airport {i}"
                if i == 2 and changed and sheet == 4:
                    name = "Other"
                rows.append(dict(zip("ABCDEFGHIJKL", [name, 2009, 1, *data["synthetic_counts"]])))
            xml = "<worksheet><sheetData>"
            for ix, row in enumerate(rows, 1):
                xml += f'<row r="{ix}">'
                for col, value in row.items():
                    kind = "s" if col == "A" and value == 0 else "str"
                    xml += f'<c r="{col}{ix}" t="{kind}"><v>{value}</v></c>'
                xml += "</row>"
            archive.writestr(f"xl/worksheets/sheet{sheet}.xml", xml + "</sheetData></worksheet>")
    return buf.getvalue()


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    page = data["html"].replace("July 2026", "January 2009")
    blob = workbook(data)

    def probe(expected, *args, html=page, content=blob, failure=None):
        with patch.object(cli.nzfetch, "fetch_text", return_value=html, side_effect=failure), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(content, "", "test")), \
                redirect_stdout(io.StringIO()) as out:
            code = cli.main(["--month", "2009-01", "--json", *args])
        result = json.loads(out.getvalue())
        assert code == expected, result
        assert result["meta"]["source_url"] == cli.URL
        if code:
            assert result["error"]["code"] == code and not result["results"]
        return result

    assert probe(0)["meta"]["total"] == 21
    found = probe(0, "--airport", "airport 1")["results"]
    assert len(found) == 1 and found[0]["aircraft_movements"]["domestic_including_regional"]["outbound"] == 2
    probe(2, "--airport", "unknown")
    probe(2, "--month", "2009-02")
    probe(2, "--month", "2025-13")
    for bad in ("", page.replace("November 2026", "November 2999"), page.replace("<html>", '<a rel="next">')):
        probe(6, html=bad)
    for bad in (b"", blob[:-40], workbook(data, size=20), workbook(data, changed=True),
                workbook(data, period="March 2009"), workbook(dict(data, columns=["wrong"])),
                workbook(dict(data, synthetic_counts=[2]*9))):
        probe(6, content=bad)
    probe(4, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, failure=TimeoutError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
