#!/usr/bin/env python3
"""Check the first page and trimmed publication labels."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
A = dict(url=cli.PREFIX + "1550-example", number="1550", date="01-Sep-2012")
B = dict(url=cli.PREFIX + "1550-other", number="1550", date="06-Sep-2012")
PAGE = SAMPLE["page"].format(cards="".join(SAMPLE["card"].format(**r) for r in (A, B)))


def fixture():
    day = cli.datetime(2026, 12, 23).date()
    rows, skipped = cli.latest(PAGE, day)
    assert len(rows) == 2 and not skipped
    assert rows[0] == cli.document(SAMPLE["document"].format(**A), A["url"], A["number"], day)
    assert rows[0]["publication"] == "Example & Sample"
    assert rows[1]["date"] == "2012-09-06"


def main():
    fixture()
    print("[PASS] fixture")
    doc = cli.lookup(["latest"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert m["returned"] == len(doc["results"]) > 0 and not m["paging_complete"]
    print("[PASS] live", m["returned"], "of", m["total"], m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
