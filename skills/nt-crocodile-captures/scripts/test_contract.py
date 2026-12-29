#!/usr/bin/env python3
"""Exercise trimmed daily capture records through both ZIP layers."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
LINK = ("https://ftp-dlrm.nt.gov.au/main.html?download&weblink=" + "a" * 32
        + "&realfilename=Wildlife_CrocCaptureZones.zip")
PAGE = ('<html>NT Crocodile Capture Zones and Daily Count Creative Commons Attribution 4.0 International'
        f'<a href="{LINK}">Download</a></html>')


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 24, tzinfo=tz)


def archive(change=None, stamp=(2026, 12, 23), cut=False, fixture="source-sample.json"):
    rows = json.loads((SKILL / "tests/fixtures" / fixture).read_text())["rows"]
    if change:
        change(rows)
    strings = []
    xml = f'<worksheet><dimension ref="A1:O{len(rows)}"/><sheetData>'
    for i, row in enumerate(rows[:-1] if cut else rows, 1):
        xml += f'<row r="{i}">'
        for key, value in row.items():
            ref = key + str(i)
            if value.isdigit():
                xml += f'<c r="{ref}"><v>{value}</v></c>'
            else:
                strings.append(value)
                xml += f'<c r="{ref}" t="s"><v>{len(strings)-1}</v></c>'
        xml += "</row>"
    book, outer = io.BytesIO(), io.BytesIO()
    with zipfile.ZipFile(book, "w") as w:
        w.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="About"/><sheet name="Daily capture"/>'
                   '<sheet name="Year total"/></sheets></workbook>')
        w.writestr("xl/worksheets/sheet2.xml", xml + "</sheetData></worksheet>")
        w.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{v}</t></si>" for v in strings) + "</sst>")
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr(zipfile.ZipInfo(cli.BOOK, stamp + (5, 30, 0)), book.getvalue())
    return outer.getvalue()


def invoke(*args, period="2026", page=PAGE, code=0, suffix="", download_url=LINK, **kwargs):
    final = cli.URL + suffix
    portal = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli, "datetime", Clock), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[portal, (archive(**kwargs), "", download_url)]):
        data = cli.lookup(["--period", period, *args])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    return data


def checks():
    path, query = LINK.split("?")
    invoke(download_url=path + "?" + "&".join(reversed(query.split("&"))))
    invoke(download_url=path, code=6)
    invoke(page=PAGE.replace("</html>", "<a rel = 'next'>Next</a></html>"), code=6)
    invoke(suffix="/")
    invoke(suffix="/other", code=6)
    invoke(change=lambda rows: rows.__delitem__(slice(1, None)), code=6)
    data = invoke()
    assert data["meta"]["total_captures"] == 3 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"] == "2026-12-22"
    assert data["meta"]["capture_methods"] == {"Trap": 3}
    assert invoke("--species", "‘Sāltwater’")["meta"]["total_captures"] == 2
    assert invoke("--species", "fresh–water")["meta"]["total_captures"] == 1
    mix = invoke("--region", "Darwin", change=lambda r: r[1].update(E="Destroyed"))
    assert mix["meta"]["capture_methods"] == {"Trap": 1, "Destroyed": 1}
    assert mix["results"][-1]["capture_methods"] == {"Destroyed": 1}
    missing = invoke(change=lambda r: r[1].pop("E"))
    assert missing["meta"]["capture_methods"] == {"Trap": 2, "Unreported": 1}
    legacy = invoke(change=lambda rows: [r.pop("E", None) for r in rows])
    assert legacy["meta"]["total_captures"] == 3
    assert legacy["meta"]["capture_methods"] == {"Unreported": 3}
    # A damaged optional method must not erase a verified capture.
    for value in ("333", "#REF!"):
        damaged = invoke("--zone", "Outside Management Zone", change=lambda r: r[1].update(E=value))
        assert damaged["meta"]["total_captures"] == 2
        assert damaged["meta"]["capture_methods"] == {"Unreadable": 1, "Trap": 1}
        assert damaged["meta"]["partial"] and damaged["meta"]["skipped_count"] == 0
        assert damaged["meta"]["unreadable_method_rows"] == [2]
    invoke(change=lambda r: r[0].update(E="Sex"), code=6)
    with patch.object(cli, "download", return_value=archive()), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--period", "2026"]) == 0
    assert "Trap 3" in out.getvalue()
    assert invoke("--zone", "Outside Management Zone")["meta"]["returned"] == 2
    row, = invoke("--species", "Freshwater", "--region", "darwin", period="2026-04")["results"]
    assert row["first"] == row["last"] == "2026-04-18" and row["zone"] == "Litchfield"
    partial = invoke(period="2024")
    assert partial["meta"]["partial"] and partial["results"][0]["zone"] is None
    assert partial["meta"]["unknown_zone_before_zone_filter"] == 1
    for change in (lambda r: r[1].pop("B"), lambda r: r[1].update(B="60000"),
                   lambda r: r[1].update(D="Fish"), lambda r: r[1].update(A="2"),
                   lambda r: r[1].update(K="333"), lambda r: r[1].update(L="555")):
        result = invoke(change=change)
        assert result["meta"]["partial"] and result["meta"]["total_captures"] == 2
        assert result["meta"]["skipped_count"] == 1 and "row 2" in result["meta"]["skipped"][0]
    invoke(change=lambda r: r[0].update(K="Area"), code=6)
    invoke(cut=True, code=6)
    assert "14 days" in invoke(stamp=(2026, 11, 20))["meta"]["notice"]
    invoke(stamp=(2027, 1, 1), code=6)
    invoke("--zone", "Litchfield", period="2024", code=6)
    # All January 2024 freshwater rows, plus a record establishing the Litchfield label.
    options = ["--species", "freshwater", "--zone"]
    empty = invoke(*options, "Litchfield", period="2024-01", fixture="empty-selection.json")
    hit = invoke(*options, "Management Zone", period="2024-01", fixture="empty-selection.json")
    assert hit["meta"]["total_captures"] == 1
    with patch.object(cli, "download", return_value=archive(fixture="empty-selection.json")), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--period", "2024-01", *options, "Litchfield"]) == 0
    assert "No matching daily records" in out.getvalue()
    meta = empty["meta"]
    assert empty["results"] == [] and meta["total"] == meta["returned"] == 0
    assert meta["total_captures"] is None and meta["paging_complete"] and not meta["partial"]
    assert "do not imply zero captures" in meta["notice"]
    invoke("--species", "freshwater", change=lambda r: r[3].pop("B"), code=6)
    for period in ("2026-13", "0000", "2027", "2026-1"):
        invoke(period=period, code=2)
    for args in (("--zone", "Harbour"), ("--region", ""), ("--species", "all"), ("--page", "2")):
        invoke(*args, code=2)
    invoke(page=PAGE + 'rel="next"', code=6)
    invoke(page=PAGE[:-10], code=6)
    invoke(page=PAGE.replace("ftp-dlrm", "example"), code=6)
    invoke(page=cli.nzfetch.RateLimited("429"), code=4)
    invoke(page=cli.nzfetch.Blocked("403"), code=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), code=5)


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
