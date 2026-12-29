#!/usr/bin/env python3
"""Check fixed widths, referral fields and the live directory."""
import json
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/directory.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    text = "\r\n".join([data["header"], *data["entries"], data["trailer"]])
    rows, _ = cli.parse(text, "000-002", date(2026, 12, 23))
    assert rows[0]["address_or_reference"] == "Refer to BSB 000-001"
    assert rows[0]["postcode"] == "0800" and rows[0]["listed_streams"] == {"E": "Electronic"}
    return text.encode()


def main():
    check_fixtures()
    print("[PASS] fixture merger, padded stream flags and leading zero")
    result = cli.lookup(["083-004"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["results"][0]["bsb"] == "083-004"
    print("[PASS] live BSB directory", result["meta"]["latest_data"], result["meta"]["total"], "records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
