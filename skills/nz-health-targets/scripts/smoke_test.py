#!/usr/bin/env python3
"""Check Health NZ results."""
from pathlib import Path
import io
import zipfile
import cli

NATIONAL = (Path(__file__).resolve().parents[1] / "tests/fixtures/table.xml").read_text()


def pack(xml):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return buf.getvalue()


def para(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def row(a, b):
    return f"<w:tr><w:tc>{para(a)}</w:tc><w:tc>{para(b)}</w:tc></w:tr>"


def areas(name, count):
    rows = "".join(row(f"Zone {i}", "71.3%") for i in range(count))
    return "<w:tbl>" + row(name, "Result") + rows + "</w:tbl>"


BODY = f'<w:document xmlns:w="{cli.W[1:-1]}"><w:body>'
for code, title in cli.TARGETS.items():
    BODY += para(title + " Q1 2026/27July – September 20262026/27 milestone = TBC")
    BODY += para("National result")
    extra = "" if code == "primary" else row("Q1 25/26", "80.0%") + row("% point change", "3.9%")
    BODY += NATIONAL.replace("</w:tbl>", extra + "</w:tbl>")
    BODY += para("Results by region and district") + areas("Region", 4) + areas("District", 20)
    BODY += para("Caveat: Comparisons to historic data")
BODY += para("eligible appointments scheduled within seven calendar days") + "</w:body></w:document>"


def fixture():
    rows = cli.parse(pack(BODY))
    assert len(rows) == 150 and rows[-25]["result"] == "83.9%"
    assert rows[-1]["provisional"] and "PHO" in rows[-1]["caveat"]


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--level", "district", "--target", "primary"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and len(result["results"]) == 20
    print("[PASS] primary care districts", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
