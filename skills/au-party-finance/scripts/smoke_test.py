#!/usr/bin/env python3
"""Exercise the party return CSV and live annual ZIP."""
import io
from pathlib import Path
import zipfile

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "returns.csv"


def archive(text, name=cli.MEMBER):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(name, text)
    return out.getvalue()


def check_fixture():
    rows = cli.parse(archive(SAMPLE.read_text()))[2024]
    assert len(rows) == 4 and rows[0]["party_group"] is None
    assert rows[1]["receipts_aud"] == 9300188 and rows[-1]["payments_aud"] == 52781603


def main():
    check_fixture()
    print("[PASS] fixture: missing group and declared amounts")
    data = cli.run(["2024-25", "--name", "Liberal Party of Australia"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    if not data["meta"]["file_rows"]:
        assert not data["results"] and "No returns listed" in data["meta"]["note"]
        print("[PASS] live header-only returns file")
        return 0
    row = next(r for r in data["results"] if r["name"] == "Liberal Party of Australia")
    assert row["financial_year"] == "2024-25" and row["receipts_aud"] >= 0
    print("[PASS] live:", data["meta"]["file_rows"], "returns, Liberal Party of Australia receipts AUD",
          row["receipts_aud"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
