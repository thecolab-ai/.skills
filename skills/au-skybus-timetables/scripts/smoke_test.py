#!/usr/bin/env python3
"""Check a trimmed schedule and a live Sunday service."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = ('<h1>Sunshine Express Timetable</h1><p>7 days a week</p><h3>Browse timetable</h3>'
        '<div id="route-plan" data-service_id="17">' + SAMPLE["menu"] + '</div>'
        + "\n".join(SAMPLE["stops"]) + '<!-- .travel-planner --><div id="footer"></div></html>')
RAW = json.dumps(SAMPLE["feed"])


def fixture():
    query, meta = cli.timetable(PAGE, "sunshine", "to", "Wed", "Australia/Melbourne")
    doc = cli.parse(RAW, query, meta)
    assert meta["returned"] == 3 and not meta["partial"]
    assert doc["results"][0]["times"]["MEL_T4"] == "06:48"
    assert meta["stops"]["SUNSTN"]["name"] == "Sunshine Station"


def main():
    fixture()
    print("[PASS] fixture: stop labels and times")
    doc = cli.lookup(["melbourne", "from", "Sun"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert len(doc["results"]) == m["returned"] > 0 and not m["partial"]
    assert m["timezone"] == "Australia/Melbourne" and m["direction"] == "from airport"
    print("[PASS] Melbourne Sunday runs", m["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
