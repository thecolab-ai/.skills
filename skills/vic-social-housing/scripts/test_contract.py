#!/usr/bin/env python3
"""Offline quarter, area, suppression and malformed workbook checks."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli
from contract_test import audit_skill
from smoke_test import FACTS, fixtures, page

PAGE = page()
AREA = ["--area", "moyhu"]
NOW = datetime(2026, 12, 23)


def book(change=None):
    rows = {
        1: {"A": "VHR location preferences at September 2026"},
        2: {"A": "notes"}, 3: {"A": "notes"}, 4: {"A": "0-4 shown as < 5"}, 5: {"A": "notes"},
        6: {"A": "New applications only. Does not include transfer applications."},
        8: {"C": "VHR Waiting List Areas", "D": "Priority Access Applicant Location Preferences",
            "H": "Total Priority Access Applicant Location Preferences", "I": "Register of Interest Applicant Location Preferences",
            "M": "Total Register of Interest Applicant Location Preferences", "N": "Total Applicant Location Preferences"},
        9: dict(zip("ABCDEFGIJKL", ["Division", "Area", "Broadband"] + cli.BEDROOMS * 2)),
        10: {"C": FACTS["area"], **dict.fromkeys("DEFGHIJKLMN", FACTS["marker"])},
        11: {"C": "Sample**", **dict(zip("DEFGHIJKLMN", [11, 12, 13, 14, 50, 20, 21, 22, 23, 86, 136]))},
        12: {"A": "Total", **dict(zip("DEFGHIJKLMN", [11, 12, 13, 14, 50, 20, 21, 22, 23, 86, 136]))},
    }
    if change:
        change(rows)
    xml, strings = "", []
    for i, cells in rows.items():
        xml += f'<row r="{i}">'
        for key, value in cells.items():
            kind = "n"
            if isinstance(value, str):
                kind = "s"
                strings.append(f"<si><t>{escape(value)}</t></si>")
                value = len(strings) - 1
            xml += f'<c r="{key}{i}" t="{kind}"><v>{value}</v></c>'
        xml += "</row>"
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", "<sheet>" + xml + "</sheet>")
    return stream.getvalue()


def invoke(code, args=AREA, html=PAGE, body=None, now=NOW, exc=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=html, side_effect=exc), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body or book(), "", cli.workbook_url(PAGE))):
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0, [])["results"][1]["total"] == 11305
    assert invoke(0)["results"][0]["total"] == "< 5"
    r = invoke(0, ["--area", "sámple"])["results"][0]
    assert r["waiting_list_area"] == "Sample**" and r["register_of_interest"]["4+ bedrooms"] == 23
    assert invoke(0, now=datetime(2027, 2, 1))["meta"]["stale"]
    invoke(2, ["--area", " "])
    invoke(2, ["--area", "no area"])
    assert invoke(0, now=datetime(2027, 7, 1))["meta"]["stale"]
    assert len(invoke(0, body=book(lambda r: r[11].update(C="Móyhu**")))["results"]) == 2
    invoke(6, now=datetime(2026, 9, 1))
    for html in (PAGE[:-10], PAGE.replace("57,604", "0"), PAGE.replace("Sep-26", "Jun-26", 1),
                 PAGE.replace("</html>", '<a rel="next"></a></html>'),
                 PAGE.replace("</html>", "<a class='next' href='?start=9'>&gt;</a></html>"), PAGE.replace("Priority", "Transfer")):
        invoke(6, html=html)
    invoke(6, body=b"truncated")
    for change in (lambda r: r.pop(12), lambda r: r[11].pop("L"), lambda r: r[11].update(C="Moyhu*"),
                   lambda r: r[1].update(A="VHR location preferences at June 2026"),
                   lambda r: r[9].update(D="2 bedrooms"), lambda r: r[10].update(N="n/a"),
                   lambda r: r[12].update(D=99, H=138, N=224)):
        invoke(6, body=book(change))
    invoke(4, exc=cli.nzfetch.Blocked("403"))
    invoke(5, exc=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, exc=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
