#!/usr/bin/env python3
"""Check example search citations and the current SBS page."""
import html
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(entries):
    anchors = []
    heading = None
    for item in entries:
        if item["sectionName"] != heading:
            heading = item["sectionName"]
            anchors.append(f'<h2>{html.escape(heading)}</h2>')
        attr = html.escape(json.dumps(item, ensure_ascii=False))
        anchors.append(f'<a data-clickevent="{attr}" href="{item["clickURL"]}">'
                       f'<span>{html.escape(item["elementText"])}</span></a>')
    return '<title>SBS Podcasts</title><main id="main-content">' + "".join(anchors) + '</main></html>'


def fixture():
    rows, skipped = cli.listings(page(SAMPLE))
    assert len(rows) == 3 and not skipped
    assert rows[0]["title"] == "Hidden example"
    assert rows[1]["title"] == "Example & sample" and rows[1]["kind"] == "collection"
    assert rows[2]["title"] == "例子"


def main():
    fixture()
    print("[PASS] fixture")
    doc = cli.lookup(["language"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert m["returned"] == len(doc["results"]) <= m["total"]
    print("[PASS] live", m["returned"], "matches of", m["total"], "skipped", m["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
