#!/usr/bin/env python3
"""Check all six reports offline and one live South East Queensland export."""
import argparse
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
FILES = {k: (ROOT / (k + ".csv")).read_text() for k in cli.URLS}


def fixtures():
    with patch.dict(cli.MIN_MONTHS, {k: 1 for k in FILES}):
        for report, body in FILES.items():
            args = argparse.Namespace(report=report, month=None, mode=None)
            data = cli.parse(body, args, {}, date(2026, 11, 1))
            meta = data["meta"]
            assert meta["returned"] == {"seq": 4, "regional": 5}.get(report, 1)
            assert meta["possibly_stale"] == (report == "regional")
    print("[PASS] six trimmed reports and period lag")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["seq", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["returned"] == len(result["results"]) == 4
    print("[PASS] live SEQ", result["meta"]["month"], result["meta"]["months_in_file"], "months")
