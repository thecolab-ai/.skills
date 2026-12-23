"""Small extracts from the Queensland directory, with a matching fixture checksum."""
import hashlib
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def check_fixtures():
    page = (FIXTURES / "resource.html").read_text()
    csv = (FIXTURES / "centres.csv").read_bytes()
    url, stamp, digest = cli.discover(page)
    assert stamp.isoformat() == "2026-12-23" and url.endswith("231226a.csv")
    assert len(cli.parse_centres(csv, digest)) == 4
    print("[PASS] fixture resource metadata and four centre records")

    def run(*args, expected=0):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = cli.main(["search", *args, "--json"])
        payload = json.loads(out.getvalue())
        assert rc == expected and payload["meta"]["retrieved_at"].endswith("Z"), payload
        if expected:
            assert payload["error"]["code"] == rc and payload["results"] == []
        return payload

    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=page) as landing, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(csv, "text/csv", url)) as download:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.AEST)
        payload = run("4034", "--limit", "1")
        assert payload["meta"]["matched"] == 2 and not payload["meta"]["complete"]
        assert payload["meta"]["source_url"] == url and payload["meta"]["latest_data"] == "2026-12-23"
        assert len(payload["results"]) == 1
        geo = run("--bbox", "153,-28,154,-27", "--mentions", "motorcycles", "ZILLMERE", "--format", "geojson")
        assert len(geo["features"]) == 1 and geo["type"] == "FeatureCollection"
        feature = geo["features"][0]
        assert feature["geometry"]["coordinates"] == [153.034651, -27.356115]
        assert "motorcycles" in feature["properties"]["not_offered"]
        centre = run("Aramac")["results"][0]
        assert centre["hours"]["Mon"] == ["9:00 - 13:00", "13:30 - 16:00"]
        assert "closed" in centre["notice"] and "inspections" in centre["not_offered"]
        old = run("Beenleigh")["results"][0]
        assert "moved" in old["notice"] and old["hours"]["Mon"] == [None, None]
        print("[PASS] fixture split hours, notices, exclusions, GeoJSON, filters and truncation")
        for args in ((), ("missing",), ("4034", "--mentions", "missing"), ("123",),
                     ("4034", "--limit", "0"), ("--bbox", "1,nan,2,3"), ("--bbox", "1,2,3,4")):
            run(*args, expected=2)
        for bad in (csv[:-10], csv.replace(b"ServiceAlert", b"changed"), b""):
            download.return_value = bad, "text/csv", url
            if bad != csv[:-10]:
                landing.return_value = page.replace(digest, hashlib.md5(bad, usedforsecurity=False).hexdigest())
            run("Aramac", expected=6)
        landing.return_value = page.replace("23 December 2026", "1 January 2020")
        download.side_effect = AssertionError("stale directory should not be fetched")
        run("Aramac", expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            landing.side_effect = exc
            failure = run("Aramac", expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fixture invalid input, stale, changed, partial, blocked and rate-limited sources")
