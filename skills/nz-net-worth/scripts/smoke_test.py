#!/usr/bin/env python3
"""Check archived survey values and one live national comparison."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/source-sample.csv").read_bytes()


def fixtures():
    args = cli.selection(["--year", "2015", "--age-group", "15-24"])
    rows, skipped, damaged, complete = cli.estimates(SAMPLE.decode(), args)
    assert not skipped and not damaged and complete
    median, mean = rows
    assert median == dict(age_group="15-24", year_ended="2015-06-30", measure="median",
                          estimate_nzd_thousands=1, lower_ci_nzd_thousands=0,
                          upper_ci_nzd_thousands=1, relative_sampling_error_percent=39.1)
    assert mean["estimate_nzd_thousands"] == 9 and mean["relative_sampling_error_percent"] == 90.7


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture 2015 ages 15-24")
    data = cli.lookup(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    assert not data["meta"]["partial"]
    assert {r["age_group"] for r in data["results"]} == set(cli.AGES.values())
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "net worth estimates")
