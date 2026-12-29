#!/usr/bin/env python3
"""Exercise the published PDF structure with synthetic rates and font references."""
from contextlib import redirect_stdout
from datetime import datetime
import io
from pathlib import Path
from unittest.mock import patch
import zlib

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
TEXT = (SKILL / "tests/fixtures/charges.txt").read_bytes()
PAGE = '<a href="https://assets.watercare.co.nz/media/test.pdf"><span>Current residential charges</span></a></html>'
NOW = datetime(2026, 6, 30)


def stream(number, raw, extra=b""):
    compressed = zlib.compress(raw)
    return (b"%d 0 obj\n<</Filter/FlateDecode%s/Length %d%s>>stream\n" %
            (number, b"/First 4" if extra else b"", len(compressed), extra)
            + compressed + b"\nendstream\nendobj\n")


def sample(body=TEXT, date="1 July 2025"):
    line = "Prices are effective from " + date + "."
    codes = sorted(set(line))
    cmap = "\n".join(f"<{i:04X}> <{ord(c):04X}>" for i, c in enumerate(codes))
    glyphs = "".join(f"{codes.index(c):04X}" for c in line)
    title = f"/C2_0 1 Tf\n1 0 0 1 0 0 Tm\n[<{glyphs}>]TJ\n".encode()
    doc = (b"%PDF-1.7\n<</Linearized 1/L 000000/O 1/N 1>>\n"
           b"1 0 obj\n<</Type/Page/Contents[2 0 R 3 0 R]/Font<</C2_0 5 0 R>>>>\nendobj\n"
           + stream(2, title + body[:130]) + stream(3, body[130:])
           + stream(4, b"5 0 <</Encoding/Identity-H/Subtype/Type0/ToUnicode 6 0 R>>", b"/N 1/Type/ObjStm")
           + stream(6, b"beginbfchar\n" + cmap.encode() + b"\nendbfchar") + b"%%EOF")
    return doc.replace(b"000000", b"%06d" % len(doc), 1)


def query(pdf, page=PAGE, now=NOW, final_page=cli.PAGE, final_pdf="https://assets.watercare.co.nz/media/test.pdf"):
    if isinstance(page, str):
        page = (page.encode(), "text/html", final_page)
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[page, (pdf, "application/pdf", final_pdf)]):
        clock.now.return_value = now
        return cli.run(["--json"])


def fixtures():
    data = query(sample(), final_page=cli.PAGE + "/")
    assert data["meta"]["latest_data"] == "2025-07-01" and data["meta"]["gst"] == "included"
    assert data["meta"]["source_url"].endswith("test.pdf") and data["meta"]["retrieved_at"].endswith("Z")
    rows = data["results"]
    assert [r["charge"] for r in rows] == ["2.20", "123.45", "5.55", "1,100.10"]
    assert "80%" in rows[2]["volume_rule"] and "90%" in rows[2]["volume_rule"]
    assert rows[-1]["basis"] == "per dwelling per year"
    assert not any("billing_rule" in r for r in rows)


def conditions():
    page = PAGE.replace("</html>", """
        <p><strong>Fixed wastewater charge</strong></p>
        <p>If your property has a water meter and wastewater connection, you will pay a fixed charge.
        This applies whether or not your property is occupied. We spread the annual fixed charge across the year.</p>
        <p>Volumetric wastewater charge</p><p>We calculate your wastewater volume at 80 per cent of your water use.</p>
        <p>‘Āllowance for outdoor activities’</p><p>We do not apply wastewater charges for 20 per cent of the water
        entering your property. This applies year–round, including winter.</p></html>""")
    data = query(sample(), page)
    rows = data["results"]
    assert "vacant" in rows[1]["billing_rule"] and "across the year" in rows[1]["billing_rule"]
    assert "20%" in rows[2]["billing_rule"] and "year-round" in rows[2]["billing_rule"]
    assert "billing_rule" not in rows[3] and "billing_rule" not in rows[0]
    changed = page.replace("80 per", "81 per").replace("whether or not", "only if")
    assert not any("billing_rule" in r for r in query(sample(), changed)["results"])
    assert "billing_rule" not in query(sample(), page.replace("20 per", "120 per"))["results"][2]
    for bad in ("25", "-20", "−20"):
        changed = query(sample(), page.replace("20 per", bad + " per"))
        assert "billing_rule" not in changed["results"][2]
        assert "80%" in changed["results"][2]["volume_rule"]
    conditional = page.replace("a fixed charge.", "a fixed charge only in summer.")
    assert "billing_rule" not in query(sample(), conditional)["results"][1]


def partial():
    original = query(sample())["results"]
    for old, new, index in ((b"$2.20", b"$2.2", 0), (b"$123.45", b"", 1), (b"$5.55", b"unknown", 2),
                            (b"90 per", b" per", 2), (b"80 per", b"81 per", 2), (b"90 per", b"120 per", 2),
                            (b"$1,100.10", b"?", 3), (b"including", b"excluding", 1), (b"litres", b"units", 2)):
        data = query(sample(TEXT.replace(old, new, 1)))
        meta = data["meta"]
        expected = original.copy()
        dropped = expected.pop(index)
        assert data["results"] == expected
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 4
        assert meta["skipped"] == [f"{dropped['service']} ({dropped['basis']})"]
    data = query(sample(TEXT.replace(b"$2.20", b"$2.2")))
    with patch.object(cli, "run", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "Water services (per 1000 litres)" in out.getvalue()


def hostile():
    pdf = sample()
    assert query(pdf, final_page=cli.PAGE + "/archive")["error"]["code"] == 6
    assert query(pdf, final_pdf="https://assets.watercare.co.nz/media/old.pdf")["error"]["code"] == 6
    for bad in (b"", pdf[:-10], pdf.replace(b"/C2_0", b"/C3_0"), sample(date="1 July 2024"),
                sample(TEXT.replace(b"litres", b"units")), sample(TEXT.replace(b"including", b"excluding")),
                sample(TEXT.replace(b"$123", b"$1<0041>23")), sample(TEXT.replace(b"Fixed charge:", b"Other:")),
                sample(TEXT.replace(b"Fixed charge:", b"Fixed charge: Fixed charge:"))):
        assert query(bad)["error"]["code"] == 6
    for page in ("", PAGE + "<a rel=next>More</a>", PAGE + PAGE, PAGE.replace("assets.", "other.")):
        assert query(pdf, page)["error"]["code"] == 6
    for now in (datetime(2025, 6, 30), datetime(2026, 7, 1)):
        assert query(pdf, now=now)["error"]["code"] == 6
    assert cli.run(["--unknown"])["error"]["code"] == 2
    assert cli.run(["--page", "2"])["error"]["code"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (PAGE.encode(), "text/html", cli.PAGE), cli.nzfetch.FetchError("PDF unavailable")]):
        data = cli.run(["--json"])
        assert data["error"]["code"] == 5 and not data["results"]
    assert query(pdf, cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert query(pdf, cli.nzfetch.Blocked("block"))["error"]["code"] == 4
    error = query(pdf, cli.nzfetch.RateLimited("429", retry_after="20"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    conditions()
    partial()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
