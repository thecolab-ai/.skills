#!/usr/bin/env python3
"""Check fare and pickup pairing."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PANEL = (FIX / "panel.html").read_text(encoding="utf-8")
SOUTH = PANEL.replace("North", "South").replace("$120", "$230").replace("7:30am", "7:45am")
PAGE = (FIX / "example.html").read_text(encoding="utf-8").replace("<!-- panels -->", (PANEL + SOUTH) * 2)
TERMS = (FIX / "terms.html").read_text(encoding="utf-8")


def fixture():
    (a, b), headline, skipped = cli.parse(PAGE)
    assert not skipped and headline["Adult"] == "From $120" and len(cli.terms(TERMS)) == 3
    assert a["fares"][0]["price"] == "$120" and b["fares"][0]["price"] == "$230"
    assert a["fares"][1]["conditions"] == "10-15 years | No under 10s"
    assert "7:45am" in b["times"] and "Fri & Sun" in b["departing"]
    assert a["fine_print"] == "Selected dates excluded"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup(["ka-uri"])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        meta = data["meta"]
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        print("[PASS] options", meta["returned"], "verified", meta["skipped_count"], "skipped")
