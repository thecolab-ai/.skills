#!/usr/bin/env python3
"""Check split tables and cancelled rows before a live season lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/season.html").read_text(encoding="utf-8")
PAGE = ('<html><div id="ship-schedule-container"></div><script id="nzca-ship-schedule-js" '
        'src="https://newzealandcruiseassociation.com/wp-content/litespeed/js/a.js?ver=b"></script></html>')
URL = "https://docs.google.com/spreadsheets/d/e/example/pubhtml/sheet?headers=false&gid=17"
SCRIPT = "var yearUrls={'2026-27':'" + URL + "'};"


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith("https://")
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def run(expected, *args, responses=None, year=2026, sheet_url=URL):
    pages = iter(responses if responses is not None else [PAGE, SCRIPT, SAMPLE])

    def respond(url, **kwargs):
        page = next(pages)
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", sheet_url if url == URL else url

    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=respond):
        clock.now.return_value = datetime(year, 12, 23)
        code, data = invoke(*args)
        assert code == expected, data.get("error")
        return data


def fixtures():
    data = run(0)
    meta = data["meta"]
    assert meta["total"] == meta["returned"] == 5 and meta["paging_complete"]
    assert meta["latest_data"] == "2026-27" and meta["source_url"] == URL
    a, b, c, d, e = data["results"]
    assert a["departure_time"] == b["arrival_time"] == "o/n" and a["guests"] == 1201
    assert c["annotations"] == d["annotations"] == ["cancelled"]
    assert c["guests"] is c["crew"] is c["departure_time"] is None
    assert e["annotations"] == ["added"] and e["departure_date"] == "2027-02-07"
    assert run(0, "--port", "BLUFF", "--ship", "star")["results"] == [a, b]
    assert run(0, "--arrival", "2027-02-06")["results"] == [e]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture tables, annotations, filters")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
        assert data["results"][-1]["departure_date"] and data["results"][0]["ship"]
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["total"])
