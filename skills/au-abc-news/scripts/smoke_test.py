#!/usr/bin/env python3
"""Check a trimmed collection and the live first page."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = cli.datetime(2026, 12, 23, 16, tzinfo=cli.timezone.utc)


def page(block):
    components = [{"component": {"props": block}}]
    data = {"props": {"pageProps": {"channelpage": {"components": components}}}}
    return ('<title data-next-head="">Just In - ABC News</title>'
            '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(data) + '</script></html>')


def fixture():
    doc = cli.parse(page(SAMPLE), "", NOW, {})
    m = doc["meta"]
    assert m["returned"] == 3 and m["partial"] and not m["paging_complete"] and not m["skipped"]
    assert m["latest_data"] == "2026-12-23T14:25:11Z"
    assert doc["results"][1]["topics"] == ["Explainer"]
    assert doc["results"][1]["first_published"] != doc["results"][1]["last_updated"]
    assert doc["results"][2]["topics"] == []


def main():
    fixture()
    print("[PASS] fixture")
    doc = cli.lookup([])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert 0 < m["returned"] == len(doc["results"]) <= m["scanned"] <= m["total"]
    assert m["returned"] + m["skipped_count"] == m["scanned"]
    print("[PASS] live", m["returned"], "of", m["total"], "skipped", m["skipped_count"], m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
