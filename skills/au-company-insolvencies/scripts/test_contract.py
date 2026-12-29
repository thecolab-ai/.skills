#!/usr/bin/env python3
"""Exercise the Series 1.4.2 layout with invented counts."""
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


def workbook(sample):
    table = deepcopy(sample["table"])
    table["11"].update({col: "Group " + col for col in cli.COLUMNS})
    table["11"].update(G="Food and Drink", H="Farming, Fishing and Forestry", K="Construction", R="Mining", Z="Unknown", AA="Total")
    for n, counts in enumerate(sample["sample_counts"], 12):
        table[str(n)] = {**dict.fromkeys(cli.COLUMNS, "0"), **counts}
    sheets = ["Contents", *["other"] * 9, "1.4.2"]
    strings = []

    def xml(rows):
        result = []
        for n, row in rows.items():
            cells = []
            for col, value in row.items():
                style = sample.get("style", "0")
                if value == "#REF!":
                    kind = "e"
                elif value.isdigit():
                    kind = "n"
                elif col == "B" and n == "5":
                    kind = "str"
                else:
                    strings.append(value)
                    value, kind = len(strings) - 1, "s"
                cells.append(f'<c r="{col}{n}" t="{kind}" s="{style}"><v>{value}</v></c>')
            result.append(f'<row r="{n}">{"".join(cells)}</row>')
        return "<worksheet><sheetData>" + "".join(result) + "</sheetData></worksheet>"

    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        tabs = "".join(f'<sheet name="{k}"/>' for k in sheets)
        if "style" in sample:
            archive.writestr("xl/theme/theme1.xml",
                             '<theme><clrScheme><accent1><srgbClr val="4F81BD"/></accent1></clrScheme></theme>')
            tint = sample.get("tint", "0.59999389629810485")
            archive.writestr("xl/styles.xml", '<styleSheet><fills><fill><patternFill patternType="none"/></fill>'
                             f'<fill><patternFill patternType="solid"><fgColor theme="4" tint="{tint}"/></patternFill></fill></fills>'
                             '<cellXfs><xf fillId="0"/><xf fillId="1" applyFill="1"/></cellXfs></styleSheet>')
        archive.writestr("xl/workbook.xml", "<workbook><sheets>" + tabs + "</sheets></workbook>")
        archive.writestr("xl/worksheets/sheet1.xml", xml(sample["contents"]))
        archive.writestr("xl/worksheets/sheet11.xml", xml(table))
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{escape(s)}</t></si>" for s in strings) + "</sst>")
    return body.getvalue()


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(args=(), data=sample, failure=None, truncate=False, redirect=None):
        body = workbook(data)

        def fetch(url, **kw):
            if failure:
                raise failure
            if url == cli.SOURCE:
                return data["listing"].encode(), "", url + ("/elsewhere" if redirect == "page" else "")
            return body[:-25] if truncate else body, "", url + (".old" if redirect == "book" else "")

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
            return cli.run(args)

    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        out = run()
        assert len(out["results"]) == 20 and out["meta"]["partial_month"]
        assert out["meta"]["latest_data"] == "2026-12-06" and out["meta"]["all_industries_companies"] == 7
        out = run(["--state", "nsw", "--month", "2026-12", "--industry", "construction"])
        assert out["results"] == [dict(industry="Construction", companies=3)]
        assert run(["--state", "VIC", "--industry", "Construction"])["results"][0]["companies"] == 0
        print("[PASS] fixture partial period, state, national and reported zero")
        for args in (["--state", "tas"], ["--industry", "made-up"], ["--state", "invalid"],
                     ["--month", "2026-13"], ["--month", "2027-01"]):
            assert run(args)["error"]["code"] == 2
        print("[PASS] fixture absent state row, unknown filters and unavailable period")
        for key, col in [("11", "E"), ("8", "C"), ("3", "C")]:
            bad = deepcopy(sample)
            bad["table"][key][col] = "changed"
            assert run(data=bad)["error"]["code"] == 6
        assert run(redirect="page")["error"]["code"] == run(redirect="book")["error"]["code"] == 6
        assert run(["--state", "“Nēw–South Wales”", "--industry", "Cōnstruction"])["results"][0]["companies"] == 3
        assert run(["--industry", "Food & Drink"])["results"][0]["industry"] == "Food and Drink"
        assert run(["--industry", "Farming Fishing and Forestry"])["results"][0]["industry"].startswith("Farming,")
        short = deepcopy(sample)
        short["table"]["7"] = {"G": "Food & Bev."}
        assert run(["--industry", "Food & Bev."], short)["results"][0]["industry"] == "Food and Drink"
        assert run()["meta"]["provisional"] is None
        for style, flag in [("0", False), ("1", True), ("2", None)]:
            marked = deepcopy(sample)
            marked["style"] = style
            marked["table"]["3"]["W"] = "Blue shading indicates figures are provisional"
            assert run(data=marked)["meta"]["provisional"] is flag
        # A theme colour can be tinted all the way to white or black.
        marked.update(style="1", tint="0")
        assert run(data=marked)["meta"]["provisional"] is True
        for tint in ("1", "-1", "invalid"):
            marked["tint"] = tint
            assert run(data=marked)["meta"]["provisional"] is None
        for invalid in ("-1", "#REF!", "not available"):
            bad = deepcopy(sample)
            bad["sample_counts"][0]["K"] = invalid
            partial = run(["--state", "NSW"], bad)
            assert len(partial["results"]) == 19 and all(r["industry"] != "Construction" for r in partial["results"])
            assert partial["meta"]["skipped"] == ["K12 New South Wales Construction"]
            assert partial["meta"]["skipped_count"] == 1 and "K12" in partial["meta"]["note"]
            assert run(["--state", "NSW", "--industry", "Construction"], bad)["error"]["code"] == 6
            assert run(["--state", "VIC", "--industry", "Mining"], bad)["results"][0]["companies"] == 4
        bad = deepcopy(sample)
        bad["sample_counts"][-1]["AA"] = "#REF!"
        assert run(data=bad)["meta"]["all_industries_companies"] is None
        bad = deepcopy(sample)
        del bad["sample_counts"][0]["F"]
        other = run(["--state", "VIC"], bad)
        assert other["meta"]["skipped"] == ["row 12 (missing region)"] and len(other["results"]) == 20
        assert run(["--state", "NSW"], bad)["error"]["code"] == 6
        # A missing state name cannot hide counts that contradict the national row.
        bad["sample_counts"][0].update(K="4", AA="4")
        assert run(data=bad).get("error", {}).get("code") == 6
        for changes in ({"AA": "4"}, {"K": "4", "AA": "4"}):
            bad = deepcopy(sample)
            bad["sample_counts"][0].update(changes)
            assert run(data=bad)["error"]["code"] == 6
        assert run(truncate=True)["error"]["code"] == 6
        clock.now.return_value = datetime(2027, 2, 1)
        assert "Stale" in run()["meta"]["note"]
        print("[PASS] fixture invalid counts, totals, changed columns, stale and truncated input")
        clock.now.return_value = datetime(2026, 12, 23)
        for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("unavailable"), 5),
                          (cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4)):
            err = run(failure=exc)["error"]
            assert err["code"] == code
            if exc.retry_after:
                assert err["retry_after"] == "15"
        print("[PASS] fixture blocked, unavailable and rate limited requests")



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
