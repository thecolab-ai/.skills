#!/usr/bin/env python3
"""Check synthetic tables and one complete live report."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch
import zlib

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
TODAY = date(2026, 3, 10)


def pdf(before="", after=""):
    pages = [SAMPLE["cover"]]
    for i, title in enumerate(cli.TABLES.values(), 1):
        lines = ["(AustraliaandNewZealandOrganDonationRegistry)", f"({title})", SAMPLE["columns"]]
        for state in cli.STATES[:-1]:
            if state == "QLD":
                lines.append(SAMPLE["sample_row"])
            else:
                lines.append(f"({state})-1000({i})-1200(0)-2400({i})")
        lines.append(f"(A)33(USTRALIA)-880({15 + 7*i})-1200(6)-2500({21 + 7*i})")
        pages.append(lines)
    data = b"%PDF-1.5\n"
    for lines in pages:
        text = "".join(f"BT\n10 20 Td [{s}]TJ\nET\n" for s in lines)
        blob = zlib.compress(text.replace(before, after).encode())
        data += f"<<\n/Length {len(blob)}\n/Filter /FlateDecode\n>>\nstream\n".encode() + blob + b"\nendstream\n"
    return data + b"%%EOF"


def sample(*args, raw=None, today=TODAY, index=SAMPLE["index"], page=SAMPLE["page"], final_index=cli.INDEX):
    replies = [(index.encode(), "text/html", final_index),
               (page.encode(), "text/html", cli.PREFIX + "february-2026"),
               (raw or pdf(), "application/pdf", SAMPLE["pdf"])]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        return cli.lookup(args, today)


def check():
    data = sample("--state", "qld")
    assert not data["meta"]["partial"] and data["meta"]["total"] == 27
    assert [r["actual_donors"] for r in data["results"]] == [15, 6, 21]
    assert sample("--month", "latest")["results"][-1]["period"] == "2026-02"
    assert sample("--month", "2026-01")["results"][-1]["recipients"] == 29
    assert sample("--month", "ytd")["results"][-1]["organs_transplanted"] == 42


if __name__ == "__main__":
    check()
    print("[PASS] fixture calendar months, split digits and cumulative counts")
    doc = cli.lookup(["--month", "latest"])
    code = doc.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", doc["error"]["message"])
    elif code:
        print("[FAIL]", doc["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(doc["results"]) == len(cli.STATES) and not doc["meta"]["partial"]
        print("[PASS] live three ANZOD tables", doc["meta"]["latest_data"])
