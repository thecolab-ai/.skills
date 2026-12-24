#!/usr/bin/env python3
"""Check published fractions and suppression on a trimmed sample and live report."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/rows.json").read_text()
INDEX = """<h3>3-month reporting period ending 30 September 2026</h3>
3-month (quarterly) report downloads
<a href="https://static.info.content.health.nz/docs/about-us/health-data/Immunisation/Quarterly_childhood_immunisation-coverage-Q1-2026-27.xlsx">Quarter 1 2026/27 - July 2026 to September 2026</a>
12-month report downloads</html>"""


def sample():
    return patch.multiple(cli, AGES={6: "6 months", 24: "24 months"},
                          DISTRICTS={"Auckland"}, REGIONS={"Northern"})


def fixture():
    with sample():
        end, _ = cli.report(INDEX)
        rows = {int(i): row for i, row in json.loads(BODY).items()}
        stamp, total = cli.parse(rows, end, "Total")
        assert stamp == "2026-10-09" and len(total) == 6
        assert total["24 months", "National total"]["percent_fully_immunised"] == 83.5
        _, pacific = cli.parse(rows, end, "Pacific")
        assert pacific["6 months", "Auckland"]["suppressed"]


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--area", "Central"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert len(result["results"]) == 7 and all(r["region"] == "Central" for r in result["results"])
    print("[PASS] live Central milestones", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
