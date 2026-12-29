#!/usr/bin/env python3
"""Build a small Word package from trimmed DAFF cells for offline checks."""
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = ('<html>All levy and export charge rates tables<a href="/sites/default/files/documents/'
        'full-breakdowns-of-levy-and-export-charge-rates.docx">Download</a></html>')


def paragraph(s):
    s = escape(s).replace("m3", 'm</w:t></w:r><w:r><w:rPr><w:vertAlign w:val="superscript"/>'
                           '</w:rPr><w:t>3').replace(" (from", '</w:t><w:br/><w:t>(from')
    return f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>"


def document(old="", new="", stamp="2026-10-20T03:48:00Z", duplicate=None):
    tables = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    if duplicate:
        repeated = tables["Field crops"][1].copy()
        repeated[-1] = duplicate
        tables["Field crops"].append(repeated)
    body = ""
    for group, rows in tables.items():
        body += paragraph(group) + "<w:tbl>"
        for row in rows:
            body += "<w:tr>" + "".join(f"<w:tc>{paragraph(cell)}</w:tc>" for cell in row) + "</w:tr>"
        body += "</w:tbl>"
    body += paragraph("n/a Not applicable.")
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("docProps/core.xml", f"<core><modified>{stamp}</modified></core>")
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{cli.W[1:-1]}"><w:body>'
                         f'{body.replace(old, new)}</w:body></w:document>')
    return buf.getvalue()


def fixture_checks():
    raw = document()
    page = PAGE
    final = None

    def fetch(url, **kwargs):
        return (page.encode() if url == cli.URL else raw), "", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch) as doc:
        out = cli.run(["--json"])
        assert out["meta"]["total"] == len(out["results"]) == 10
        assert out["meta"]["source_url"].endswith(".docx") and out["meta"]["retrieved_at"].endswith("Z")
        assert out["meta"]["latest_data"] == "2026-10-20T03:48:00Z"
        row, = cli.run(["--search", "WHEAT"])["results"]
        assert row["components"]["Research and development"].startswith("0.99%")
        assert row["rate"] == "1.02% of the sale value or market value"
        assert cli.run(["--search", "Forestry"])["results"][0]["rate"] == "18.5 cents per m³"
        a, b = cli.run(["--search", "Chestnut"])["results"]
        assert " (from 1 October" in a["charge_type"] and a["rate"].startswith("14 cents")
        assert "up to 30 September" in b["charge_type"] and b["rate"].startswith("11 cents")
        assert a["components"]["Biosecurity response"] == "nil"
        assert a["components"]["National residue testing"] == "n/a"
        assert cli.run(["--search", "zzzz"])["error"]["code"] == 2
        assert cli.run(["--search", "“Whēat–levy”"])["results"] == [row]
        assert len(cli.run(["--search", "buffalo export"])["results"]) == 1
        raw = document("Fresh grapes", "Fresh grapes (more than 3,000 tonnes)")
        for term in ("wine grapes 3,000 tonnes", "wine grapes 3000 tonnes"):
            assert cli.run(["--search", term])["meta"]["matched"] == 1
        assert cli.run(["--search", "wine grapes 3 tonnes"])["error"]["code"] == 2
        raw = document("Buffalo exported", "Buffalo valued at more than $75 per head")
        assert cli.run(["--search", "buffalo $75"])["meta"]["matched"] == 1
        raw = document("Buffalo export charge", "Buffalo owner export charge")
        assert cli.run(["--search", "buffalo export"])["results"][0]["charge_type"] == "Buffalo owner export charge"
        raw = document(duplicate=row["rate"])
        assert cli.run(["--search", "wheat"])["meta"]["skipped"] == 1
        raw = document(duplicate="99% of sale value")
        conflicting = cli.run([])
        assert conflicting["meta"]["skipped"] == 2 and len(conflicting["results"]) == 9
        assert cli.run(["--search", "wheat"])["error"]["code"] == 6
        raw = document("superscript", "subscript")
        assert "Forestry row 2" in cli.run([])["meta"]["warning"]
        raw = document("Wheat", "")
        partial = cli.run([])
        assert len(partial["results"]) == 9 and partial["meta"]["skipped"] == 1
        assert "Field crops row 2" in partial["meta"]["warning"]
        assert cli.run(["--search", "wheat"])["error"]["code"] == 6
        for raw in (raw[:-40], b"", document("Product", "Commodity"), document("Forestry", "Trees"),
                    document(stamp="2099-01-01T01:00:00Z")):
            assert cli.run([])["error"]["code"] == 6
        raw = document()
        final = cli.URL
        assert cli.run([])["error"]["code"] == 6
        final = cli.URL + "/other"
        assert cli.run([])["error"]["code"] == 6
        final = None
        page = PAGE * 2
        assert cli.run([])["error"]["code"] == 6
        doc.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.run([])["error"]["retry_after"] == "60"
        doc.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run([])["error"]["code"] == 4
        doc.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    from contract_test import audit_skill
    report = audit_skill(ROOT)
    fixture_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
