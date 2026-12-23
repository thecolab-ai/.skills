#!/usr/bin/env python3
"""Check region labels offline and live alert structure."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(kind="public", listing=None):
    if listing is None:
        listing = SAMPLE["notice"] + SAMPLE["other"]
    return (f'<meta name="dcterms.modified" content="{SAMPLE["modified"]}" />'
            f'<h1>{kind.title()} bus alerts and route changes</h1>'
            '<div id="intro_1"><p>Notices are published below.</p></div>' + listing
            + '<div id="contact_3"><h2>Contact</h2></div></html>')


def fixture():
    doc = cli.parse(page(), "public", {}, cli.date(2026, 12, 24))
    assert doc["meta"]["page_age_days"] == 20 and doc["meta"]["returned"] == 2
    darwin, alice = doc["results"][0]["entries"][1:]
    assert darwin["group"] == "Darwin" and darwin["text"].endswith("Sunday timetable")
    assert alice["group"] == "Alice Springs" and alice["text"].endswith("no services")


def main():
    fixture()
    print("[PASS] fixture: regions and dates")
    doc = cli.lookup(["public"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5) or (error["code"] == 2 and doc["meta"].get("total") == 0)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert m["returned"] == len(doc["results"]) > 0 and m["latest_data"]
    assert all(row["title"] and row["entries"] for row in doc["results"])
    print("[PASS] live sections", m["returned"], "partial", m["partial"], "modified", m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
