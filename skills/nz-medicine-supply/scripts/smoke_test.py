#!/usr/bin/env python3
"""Check date and tag mapping, then the live index."""
from datetime import date
import json
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/notices.json").read_text()
PAGE = """<div id="medicineIndexApp" data-appData="{&quot;Root&quot;:7967,&quot;TotalCount&quot;:3,
&quot;TypeList&quot;:[{&quot;Title&quot;:&quot;Brand change&quot;,&quot;Count&quot;:1},
{&quot;Title&quot;:&quot;Supply issue&quot;,&quot;Count&quot;:2},
{&quot;Title&quot;:&quot;Hospital only&quot;,&quot;Count&quot;:1}]}" ></div></html>"""


def fixture():
    info, url = cli.index(PAGE)
    rows, counts, skipped = cli.parse(info, json.loads(SAMPLE)["Data"], date(2026, 12, 24))
    assert not skipped and url.endswith("/7967") and counts["Supply issue"] == 2
    assert rows[1]["updated"] == "2026-12-21" and "Calcitriol" in rows[1]["title"]
    assert set(rows[2]["types"]) == {"Supply issue", "Hospital only"}


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
    print("[PASS] live notices", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
