#!/usr/bin/env python3
"""Contract and parser checks without network access. Report fixtures hold the text lines read from the PDFs."""
import json
import zlib
from datetime import date
from unittest.mock import patch

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from contract_test import audit_skill

LIST = cli.START + "/2026-season-reports"
FILES = "https://www.summerfruitnz.co.nz/assets/2026-pictures/"
DEC, NOV = FILES + "2026-12-23-December-Season-Summary-2026.pdf", FILES + "2026-11-11-p-Mid-Nov-season-summary-2026.pdf"
PAGE = fixture("season-page.html").decode()
REPLIES = {cli.START: fixture("industry.html"), LIST: PAGE, DEC: fixture("report-december.json"), NOV: fixture("report-november.json")}


def ask(*args, changes=None, today=date(2026, 12, 30), **kw):
    with patch.object(cli.pdf_text, "read_pdf", json.loads):
        return invoke(*args, replies={**REPLIES, **(changes or {})}, today=today, **kw)


def check_reports() -> None:
    data = ask("reports")
    assert [(r["date"], r["url"]) for r in data["results"]] == [("2026-12-23", DEC), ("2026-11-11", NOV)]
    assert data["meta"]["latest_data"] == "2026-12-23" and data["meta"]["season"] == "2026-27"
    none = ask("reports", changes={LIST: PAGE.replace(".pdf", ".jpg")})  # a new season before its first report
    assert none["results"] == [] and "no reports yet" in none["meta"]["note"]
    assert ask("observations", changes={LIST: PAGE.replace(".pdf", ".jpg")})["results"] == []
    odd = ask("reports", changes={LIST: PAGE.replace("23 December report", "New report").replace("2026-12-23-", "")})
    assert len(odd["results"]) == 1 and odd["meta"]["partial"] and "no readable date" in odd["warnings"][0]
    assert cli.report_date("8 January report", "/assets/january.pdf", "2026-27") == date(2027, 1, 8)
    ask("reports", changes={cli.START: fixture("industry.html").replace(b"Season Reports", b"News")}, expected=6)


def check_observations() -> None:
    data = ask("observations")
    assert "December 2027" in data["warnings"][0]  # the report's own heading is wrong. Its listed date is used
    assert all(r["report_date"] == "2026-12-23" and r["regions"] for r in data["results"])
    assert any("390 GDDs" in r["text"] and r["regions"] == ["Central Otago", "Hawke's Bay"] for r in data["results"])
    text = json.dumps(data, ensure_ascii=False)
    assert "Figure 1" not in text and "ﬂ" not in text and "Lawn Road |" not in text
    both = ask("observations", "--report", "all", "--region", "central-otago", "--topic", "apricots")
    assert [r["report_date"] for r in both["results"]] == ["2026-11-11"] and "week or so ahead" in both["results"][0]["text"]
    assert both["meta"]["reports_read"] == ["2026-12-23", "2026-11-11"] and both["meta"]["other_passages_not_shown"] > 0
    none = ask("observations", "--topic", "kiwifruit")
    assert none["results"] == [] and "kiwifruit" in none["meta"]["note"]
    assert "days old" in ask("observations", today=date(2027, 6, 1))["warnings"][0]


def check_partial() -> None:
    """One bad report never kills the others, and a report left out is always counted."""
    broken = {NOV: base.nzfetch.FetchError("HTTP 404")}
    ask("observations", "--report", "all", "--region", "central-otago", "--topic", "apricots", changes=broken, expected=5)
    ask("stations", "--report", "all", changes={DEC: base.nzfetch.FetchError("timed out")}, expected=5)
    for command in ("observations", "stations"):
        data = ask(command, "--report", "all", changes=broken)
        assert data["results"] and data["meta"]["reports_read"] == ["2026-12-23"], data
        assert data["meta"]["partial"] and data["meta"]["skipped"] == 1 and "2026-11-11 was left out" in " ".join(data["warnings"])
    ask("observations", "--report", "all", changes={**broken, DEC: base.nzfetch.FetchError("timed out")}, expected=5)
    ask("observations", "--report", "all", changes={NOV: base.nzfetch.Blocked("HTTP 403")}, expected=4)
    odd = ask("observations", changes={LIST: PAGE.replace("23 December report", "New report").replace("2026-12-23-", "")})
    assert odd["meta"]["partial"] and "no readable date" in " ".join(odd["warnings"])  # it may be the newest one
    # 'cherry' also finds "cherries": the Central Otago passage has no "cherry".
    cherry = ask("observations", "--report", "2026-11-11", "--topic", "cherry")["results"]
    assert [r["regions"] for r in cherry] == [["Central Otago"]]
    assert cherry == ask("observations", "--report", "2026-11-11", "--topic", "cherries")["results"]
    assert cli.singular("Peaches, apricots and grass") == "peach apricot and grass"


def check_stations() -> None:
    rows = ask("stations")["results"]
    assert [r["station"] for r in rows] == ["Cromwell", "Rockview", "Ettrick", "Lawn Road", "Bayview", "Twyford"]
    # The PDF spaces this one as "158 .6" and "24 3".
    assert rows[2] == {"station": "Ettrick", "region": "Central Otago", "rainfall_mm": 158.6, "evapotranspiration_mm": 243.0,
                       "since": "2026-11-01", "report_date": "2026-12-23", "url": DEC}
    assert len(ask("stations", "--region", "hawkes-bay")["results"]) == 3
    assert "no station table" in ask("stations", "--report", "2026-11-11")["meta"]["note"]
    body = REPLIES[DEC].decode()
    odd = ask("stations", changes={DEC: body.replace('"42.8"', '"n/a"')})
    assert len(odd["results"]) == 5 and odd["meta"]["partial"] and "Lawn Road" in " ".join(odd["warnings"])
    ask("stations", changes={DEC: body.replace('"ET"', '"Wind"')}, expected=6)
    ask("stations", changes={DEC: body.replace("since 1 November 2026", "this season")}, expected=6)


def check_input() -> None:
    for args in (("observations", "--region", "otago-ish"), ("observations", "--report", "2026-10-01"), ("observations", "--report", "last"),
                 ("observations", "--topic", ""), ("stations", "--topic", "rain"), ("nothing",)):
        ask(*args, expected=2)
    check_failures(cli.START, "reports")
    for failure, code in ((base.nzfetch.Blocked("HTTP 403"), 4), (base.nzfetch.FetchError("HTTP 404"), 5)):
        ask("observations", changes={DEC: failure}, expected=code)
    invoke("observations", replies={**REPLIES, DEC: b"<html>not a pdf</html>"}, expected=6)


def tiny_pdf() -> bytes:
    """A one-page synthetic PDF, to run the PDF reader itself."""
    show = b"BT /F1 12 Tf 72 700 Td (Rainfall 110.1 mm) Tj 0 -20 Td (Station) Tj 200 0 Td (Cromwell) Tj ET"
    packed = zlib.compress(show)
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 4 0 R>>>>/Contents 5 0 R>>",
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding/FirstChar 32/LastChar 122/Widths[" + b"500 " * 91 + b"]>>",
               b"<</Length %d/Filter/FlateDecode>>stream\n" % len(packed) + packed + b"\nendstream"]
    out, places = b"%PDF-1.4\n", []
    for number, item in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj" % number + item + b"endobj\n"
    table = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in places)
    return out + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % table


def check_reader() -> None:
    page = cli.pdf_text.read_pdf(tiny_pdf())[0]
    assert [r["text"] for r in page["rows"]] == ["Rainfall 110.1 mm", "Station | Cromwell"], page
    assert page["rows"][1]["starts"] == [72.0, 272.0] and page["rows"][0]["y"] > page["rows"][1]["y"]


def check_all() -> None:
    for check in (check_reports, check_observations, check_partial, check_stations, check_input, check_reader):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
