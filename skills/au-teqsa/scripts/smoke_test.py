#!/usr/bin/env python3
"""Check the college fixture and one live provider."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/provider.html").read_text()
SLUG = "monash-college-pty-ltd"
URL = cli.ROOT + "/provider/" + SLUG


def fixtures():
    row = cli.parse(SAMPLE, URL)["results"][0]
    assert row["provider_id"] == "PRV12139" and row["cricos_code"] == "01857J"
    assert row["provider_name"] == "Monash College Pty Ltd" and row["trading_names_text"] == "Monash College"
    assert row["registration_status"] == "Registered, registration renewal date 19/07/2029"
    assert row["self_accrediting_authority"] == "No"


def main():
    fixtures()
    print("[PASS] fixture registration wording and codes")
    data = cli.lookup([SLUG, "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row = data["results"][0]
    assert row["provider_id"] == "PRV12139" and row["registration_status"]
    print("[PASS] live", row["provider_name"], row["registration_status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
