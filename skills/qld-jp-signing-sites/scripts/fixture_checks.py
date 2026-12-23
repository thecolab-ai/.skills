"""Trimmed site records and links from the public Queensland JP directory."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "sites.html").read_text()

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
            patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.AEST)
        payload = run("4157", "--limit", "1")
        meta = payload["meta"]
        assert meta["matched"] == 2 and not meta["complete"] and meta["returned"] == 1
        assert meta["source_url"] == cli.PAGE and meta["latest_data"] == "2026-12-21"
        assert "closed over Christmas" in meta["page_notices"][0]
        site = payload["results"][0]
        assert "2nd and 4th Monday" in site["closure"] and site["hours"]["Mon"] == ["10:00-12:00", None]
        assert site["url"].endswith("title=Capalaba%20Library")
        geo = run("--bbox", "153,-28,154,-27", "bulimba", "--format", "geojson")
        assert len(geo["features"]) == 1 and geo["type"] == "FeatureCollection"
        feature = geo["features"][0]
        assert feature["geometry"]["coordinates"] == [153.0627386, -27.4520453]
        assert feature["properties"]["hours"]["Sat"] == ["11:00-12:00", "12:00-13:00"]
        assert feature["properties"]["operating_hours"] is None
        childers = run("childers")["results"][0]
        assert "Saturday" in childers["operating_hours"] and childers["hours"]["Sat"] == [None, None]
        print("[PASS] fixture closure exceptions, inconsistent hours, GeoJSON, filters and totals")
        for args in ((), ("missing",), ("123",), ("4157", "--limit", "0"),
                     ("--bbox", "1,nan,2,3"), ("--bbox", "1,2,3,4")):
            run(*args, expected=2)
        for bad in ("", page[:-20], page.replace("Updated", "Changed"), page.replace("2026-12-21", "2010-01-01"),
                    page.replace("</div>", ""), page.replace("2026-11-16", "2099-01-01"),
                    page.replace(">Childers Library</a>", ">Other</a>"), '<a rel="next">' + page,
                    page.replace("153.0627386", "0"), page.replace("window.rawData = [", "window.rawData = []")):
            fetch.return_value = bad
            run("Bulimba", expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run("Bulimba", expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fixture unknown, stale, changed, paged, partial, blocked and rate-limited sources")
