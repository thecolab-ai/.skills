#!/usr/bin/env python3
"""Check split script chunks and both dated park calendars."""
from datetime import date
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(data=SAMPLE):
    stream = json.dumps(data, separators=(",", ":"))
    scripts = "".join(f"<script>self.__next_f.push({json.dumps([1, chunk])})</script>"
                      for chunk in [stream[:70], stream[70:]])
    return (f'<html><link rel="canonical" href="{cli.URL}"/>'
            '<script id="json-ld-web-page">{"dateModified":"2026-10-13"}</script>' + scripts + "</html>")


def fixture():
    day = date(2027, 1, 3)
    rows, meta = cli.parse(page(), day, day, date(2026, 12, 24))
    assert [r["last_entry"] for r in rows] == ["19:10", "17:15"]
    assert [r["closing"] for r in rows] == ["20:00", "18:00"]
    assert not meta["partial"] and meta["total"] == 2


if __name__ == "__main__":
    fixture()
    print("[PASS] distinct park schedules")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        m = data["meta"]
        assert not m["skipped"] and len(data["results"]) + len(m["unknown"]) == 2
        print("[PASS]", m["total"], "source dates", m["coverage"])
