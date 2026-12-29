#!/usr/bin/env python3
"""Check category joins offline and one live material lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
REGISTER, CATEGORIES = SAMPLE["register"], SAMPLE["categories"]


def check_fixture():
    rows = {r["license_reg"]: r for r in cli.join(REGISTER, CATEGORIES, NOW.date())}
    assert rows["R0322"]["categories"] is None
    assert len(rows["R0005"]["categories"]) == 2 and rows["R0005"]["expiry"] == "2029-01-23"
    assert "Televisions" in rows["L0004"]["categories"][0]
    print("[PASS] fixture missing categories and one-to-many labels")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--category", "Asphalt", "--kind", "facility", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live register exit {code}")
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all(r["type"] == "Licence" and all("asphalt" in c.lower() for c in r["categories"])
               for r in data["results"])
    print("[PASS] live asphalt facilities", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
