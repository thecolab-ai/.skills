#!/usr/bin/env python3
"""Offline checks for site selection, location and missing data."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, SAMPLE, fixtures
from contract_test import audit_skill


def check(args, code=0, source=SAMPLE, minimum=3):
    output = io.StringIO()
    with patch.object(cli, "MIN_SITES", minimum), patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), \
            redirect_stdout(output):
        assert cli.main(args) == code, output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    fixtures()
    args = ["--service", "95"]
    for fmt in (["--json"], ["--format", "json"], ["--format=json"]):
        data = check(args + fmt)
        assert data["meta"]["total"] == 3 and data["meta"]["paging_complete"]
        row, = data["results"]
        assert row["site_labels"] == ["Diesel Stop"] and "Premium 95" in row["listed_services"]
        check(["--query", ""] + fmt, 2)
        check(args + fmt, 5, cli.nzfetch.FetchError("timeout"))
    geo = check(["--bbox", "176,-40,177,-39", "--format", "geojson"])
    pt, = geo["features"]
    assert pt["geometry"] == {"type": "Point", "coordinates": [176.25, -39.01]}
    missed = check(["--bbox", "170,-46,171,-45", "--format=geojson"], 2)
    assert "availability unknown" in missed["error"]["message"]
    for bad in ([], ["--query", "nowhere"], ["--service", "lpg"], ["--bbox", "1,nan,3,4"]):
        check([*bad, "--json"], 2)
    query = [*args, "--json"]
    check(query, 6, minimum=cli.MIN_SITES)
    for old, new in (("</html>", ""), ("GoClear", "Unknown"), ("sample-0", "sample-1"),
                     ("174.25", "null"), ("174.25", "200"), ('"EV": "0"', '"EV": 0'),
                     ('"OPENINGSOON"', '"OPENING"'), (";</script>", ";"),
                     ("</html>", '<link rel="next"></html>'),
                     ("</html>", '<a href="/two"><span>Next</span></a></html>')):
        assert old in SAMPLE
        check(query, 6, SAMPLE.replace(old, new, 1))
    check(query, 4, cli.nzfetch.Blocked("403"))
    limited = check(query, 4, cli.nzfetch.RateLimited("429", retry_after="15"))
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    main()
    print("[PASS] fixture services, combined filters, malformed pages and network errors")
