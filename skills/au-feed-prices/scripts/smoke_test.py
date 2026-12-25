#!/usr/bin/env python3
"""Check listing shape and the latest hay report."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = '<html><p>{insights}</p><p>{historical}</p><a href="{link}">Download</a></html>'.format(**SAMPLE)


def check_fixture():
    day, link = cli.edition(PAGE, "hay")
    assert str(day) == "2026-12-18" and link == SAMPLE["link"]


if __name__ == "__main__":
    check_fixture()
    live = cli.lookup(["hay", "--variety", "straw"])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", live["error"]["message"])
    else:
        assert len(live["results"]) == 11 and live["meta"]["units"].startswith("AUD"), live
        print("[PASS] live listing and 11 straw series", live["meta"]["latest_data"])
