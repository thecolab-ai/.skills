#!/usr/bin/env python3
"""Check all NSW toll table layouts and one live page."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def invoke(source, code=0, road=None):
    out = io.StringIO()
    args = ["--json"] if road is None else ["--json", "--road", road]
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def exercise_fixtures():
    doc = json.loads(SAMPLE.read_text(encoding="utf-8"))["html"]
    data = invoke(doc)
    assert data["meta"]["total_matches"] == 13 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2026-12-11" and data["meta"]["effective_date"] is None
    m2, = invoke(doc, road="m2")["results"]
    assert m2["by_class"]["Class B"]["North Ryde (Mainline)"] == "$32.23"
    harbour, = invoke(doc, road="Harbour")["results"]
    assert harbour["by_time"]["Weekdays: 6:30am–9:30am"] == "$4.55" and len(harbour["by_time"]) == 6
    m7, = invoke(doc, road="M7")["results"]
    assert "cents/kilometre" in m7["by_class"]["Class A"] and "unclear" in m7["warning"]
    assert "unlabelled" in invoke(doc, road="M4-M8")["results"][0]["warning"]
    print("[PASS] fixture M2 toll points, time bands, vehicle classes and ambiguous units")
    assert "over 90" in invoke(doc.replace("2026-12-11", "2020-01-01"))["meta"]["scope"]
    for search in (" ", "unknown"):
        invoke(doc, 2, search)
    for old, new in (("</html>", ""), ("2026-12-11", "2099-01-01"), ("Cost", "Charge"),
                     ("$4.55", ""), ("North Ryde", "Other"), ("<html>", '<html><a rel="next">'),
                     ("Westlink", "New"), ("<td>Class B</td>", "<td>Class A</td>")):
        invoke(doc.replace(old, new, 1), 6)
    invoke("", 6)
    print("[PASS] fixture incomplete, changed, paged, old and future data, invalid road")
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("unavailable"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] fixture blocked, unavailable and rate limited")


def main():
    exercise_fixtures()
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live query exit code {code}: {data['error']['message']}")
        return 0
    assert code == 0, data
    assert len(data["results"]) == len(cli.LAYOUTS)
    print("[PASS] live toll sections", len(data["results"]), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
