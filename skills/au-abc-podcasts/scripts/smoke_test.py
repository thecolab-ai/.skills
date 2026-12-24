#!/usr/bin/env python3
"""Check an episode collection fixture and the live listing."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = cli.datetime(2026, 12, 24, tzinfo=cli.timezone.utc)
PATH = cli.PREFIX + "example"


def page(data):
    raw = json.dumps({"props": {"pageProps": data}})
    return (f'<link rel="canonical" href="{cli.BASE}{PATH}">'
            f'<script id="__NEXT_DATA__" type="application/json">{raw}</script></html>')


def fixture():
    doc = cli.parse(page(SAMPLE), PATH, NOW)
    a, b = doc["results"]
    assert doc["meta"]["total"] == 2 and not doc["meta"]["partial"]
    assert a["duration_seconds"] == 904 and b["duration_seconds"] is None
    assert a["published_utc"] == "2026-12-23T15:00:00Z"
    assert "%C3%B1" in a["url"] and "/other/" in b["url"]


def main():
    fixture()
    print("[PASS] fixture")
    doc = cli.lookup(["abc-news-daily"])
    if "error" in doc:
        err = doc["error"]
        skip = err["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", err["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert 0 < len(doc["results"]) == m["returned"] <= m["scanned"] <= m["total"]
    print("[PASS] live", m["returned"], "of", m["total"], m["latest_data"], "skipped", m["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
