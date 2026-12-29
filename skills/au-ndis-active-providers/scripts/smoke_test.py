#!/usr/bin/env python3
"""Check a trimmed NDIA export, then a single latest lookup."""
import csv
from datetime import date
from io import StringIO
from itertools import product
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
DAY = date(2026, 9, 30)
def example():
    # Keep the real header, labels and two totals. Generate synthetic children
    # so every aggregate has detail without redistributing the entire file.
    header, national, *rest = csv.reader(SAMPLE["rows"])
    stamp, state, district, group, _, _, count = rest[-1]
    out = StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows([header, national])
    for labels, n in [([state, district, group, "35 to 44", "Core"], count),
                      (["WA", "Wheat Belt", "Visual Impairment", "65+", "Capital"], int(national[-1])-int(count))]:
        for values in product(*[("ALL", label) for label in labels]):
            if any(v != "ALL" for v in values):
                writer.writerow([stamp, *values, n])
    return out.getvalue().encode()


DATA = example()


def fixture(*args, page=SAMPLE["index"], body=DATA, today=DAY):
    page = page.replace("3.9MB", f"{len(DATA)/1048576:.8f}MB")
    with patch.object(cli, "read", side_effect=[page.encode(), body]):
        return cli.lookup(args, today)


def check():
    data = fixture("--district", "Barossa, Light and Lower North", "--disability", "autism", "--state", "sa")
    assert data["results"][0]["active_providers"] == 79
    assert data["meta"]["latest_data"] == "2026-09-30"
    assert fixture()["results"][0]["active_providers"] == 11083


if __name__ == "__main__":
    check()
    print("[PASS] fixture quoted district, exact group and national count")
    result = cli.lookup([])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", result["error"]["message"])
    elif "error" in result:
        print("[FAIL]", result["error"]["message"])
        raise SystemExit(result["error"]["code"])
    else:
        row, = result["results"]
        assert row["active_providers"] > 0 and row["quarter_end"] == result["meta"]["latest_available"]
        print("[PASS] live national active provider count", row["quarter_end"], row["active_providers"])
