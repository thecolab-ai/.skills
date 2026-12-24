#!/usr/bin/env python3
"""Check APRA's three linked sheets using trimmed corporate rows."""
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["--name", "Super", "--limit", "1"]


def workbook(data):
    body = io.BytesIO()
    strings = []
    with zipfile.ZipFile(body, "w") as archive:
        sheets = "".join(f'<sheet name="{k}"/>' for k in cli.HEADERS)
        archive.writestr("xl/workbook.xml", "<workbook><sheets>" + sheets + "</sheets></workbook>")
        for idx, key in enumerate(cli.HEADERS, 1):
            rows = []
            for n, row in enumerate(data[key], 1):
                cells = []
                for letter, v in row.items():
                    cells.append(f'<c r="{letter}{n}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(v)
                rows.append(f'<row r="{n}">{"".join(cells)}</row>')
            last = max(data[key][0])
            archive.writestr(f"xl/worksheets/sheet{idx}.xml",
                             f'<worksheet><dimension ref="A1:{last}{len(rows)}"/>'
                             f'<sheetData>{"".join(rows)}</sheetData></worksheet>')
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{escape(s)}</t></si>" for s in strings) + "</sst>")
    return body.getvalue()


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(args=ARGS, data=sample, failure=None, truncate=False):
        body = workbook(data)
        with patch.object(cli.nzfetch, "fetch_text", return_value=data["listing"]), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure,
                             return_value=(body[:-24] if truncate else body, None, None)):
            return cli.run(args)

    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        out = run()
        assert out["meta"]["total"] == 3 and out["meta"]["next_offset"] == 1
        row, = out["results"]
        assert row["licence"] == "L0000796" and row["mysuper_products"][0]["product_unique_identifier"] == "65714394898856"
        second = run([*ARGS, "--offset", "1"])
        assert second["results"][0]["fund_name"] == "Aware Super" and not second["results"][0]["mysuper_products"]
        last = run([*ARGS, "--offset", "2"])
        assert last["meta"]["paging_finished"] and last["meta"]["next_offset"] is None
        print("[PASS] fixture trustee links, empty product list and three fund pages")
        out = run(["--abn", "19 905 422 981"])
        assert out["results"] == run(["--registration", "r1067088"])["results"]
        assert len(out["results"][0]["mysuper_products"]) == 2
        print("[PASS] fixture exact ABN and registration with multiple products")
        for args in (["--name", "absent"], ["--registration", "R0000000"], ["--abn", "broken"], [*ARGS, "--offset", "3"]):
            assert run(args)["error"]["code"] == 2
        print("[PASS] fixture invalid query and absent fund or page")
        for title, index, col, value in (("List of RSE", 0, "A", "other"), ("List of Licensee", 1, "A", "00000000000"),
                                         ("MySuper Products", 2, "H", "65714394898856"),
                                         ("MySuper Products", 2, "E", "R1001693"), ("List of RSE", 2, "E", "")):
            bad = deepcopy(sample)
            bad[title][index][col] = value
            assert run(data=bad)["error"]["code"] == 6
        assert run(truncate=True)["error"]["code"] == 6
        paged = dict(sample, listing=sample["listing"].replace("</html>", "<a class='next' href='/2'>2</a></html>"))
        assert run(data=paged)["error"]["code"] == 6
        clock.now.return_value = datetime(2027, 3, 1)
        assert "35 days old" in run()["meta"]["note"]
        print("[PASS] fixture changed headings, broken links, duplicate product, stale and truncated register")
        clock.now.return_value = datetime(2026, 12, 23)
        for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("unavailable"), 5),
                          (cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4)):
            err = run(failure=exc)["error"]
            assert err["code"] == code
            if exc.retry_after:
                assert err["retry_after"] == "15"
        print("[PASS] fixture blocked, unavailable and rate limited requests")


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
