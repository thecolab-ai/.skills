#!/usr/bin/env python3
"""Check reduced outdoor tool pages then one live pressure washer."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
LIST = (FIXTURES / "list.html").read_text()
TRIMMER = (FIXTURES / "trimmer.html").read_text()
BLOWER = (FIXTURES / "blower.html").read_text()
MODEL = "CG36DB(H4Z)"


def invoke(*args, pages=(LIST, TRIMMER), expected=0):
    with patch.object(cli, "fetch", side_effect=pages):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"].startswith(cli.INDEX) and doc["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert not doc["results"]
    return doc


def fixtures():
    assert invoke()["meta"]["total"] == 2
    doc = invoke(MODEL.lower())
    assert not doc["meta"]["partial"]
    rows = doc["results"][0]["specifications"]
    assert rows[2] == ["Run Time per charge*", "Eco", "122 minutes"]
    assert rows[-1][0].startswith("*1: Time will vary")
    doc = invoke("RB18DC(H4Z)", pages=[LIST, BLOWER])
    assert doc["meta"]["partial"] and "RB18DC(DS4Z)" in doc["meta"]["warning"]
    assert doc["results"][0]["specifications"] is None


if __name__ == "__main__":
    fixtures()
    print("[PASS] reduced pages")
    doc = cli.lookup(["AW18DBL(HRZ)"])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live", doc["meta"]["total"], "models, washer kit", len(doc["results"][0]["specifications"]), "rows")
