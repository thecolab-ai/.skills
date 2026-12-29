#!/usr/bin/env python3
"""Check ticket pairings and seasonal hours before reading the live page."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/tower.html").read_text(encoding="utf-8")
XML = f"<urlset><url><loc>{cli.URL}</loc><lastmod>2026-10-14</lastmod></url></urlset>"


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] in (cli.INDEX, cli.URL)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def run(pages, expected, *args, redirect=lambda url: url):
    replies = [(page.encode(), "", redirect(url)) if isinstance(page, str) else page
               for url, page in zip((cli.INDEX, cli.URL), pages)]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=replies):
        clock.now.return_value = datetime(2026, 12, 23)
        code, data = invoke(*args)
        assert code == expected, data.get("error")
        return data


def fixture():
    data = run([XML, SAMPLE], 0)
    meta = data["meta"]
    row, = data["results"]
    assert meta["latest_data"] == "2026-10-14" and "age 2 unknown" in meta["warning"]
    assert meta["price_rows"] == 9 and meta["hours_rows"] == 7 and meta["paging_complete"]
    tickets = row["prices"]["Ticket Prices"]
    assert tickets[0] == {"ticket": "Adult (15+)", "price_nzd": "$41"}
    assert tickets[3]["price_nzd"] == "Free" and tickets[-1]["price_nzd"] == "$2 / $6"
    assert row["prices"]["Annual Pass"][0]["price_nzd"] == "$101"
    assert row["hours"][3]["last_entry"] == "19:45"
    assert row["hours"][-1] == dict(season="December – January", days="Daily",
                                    opens="09:10", closes="21:30", last_entry="20:45")


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture tickets and seasonal hours")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(code)
    else:
        row, = data["results"]
        assert row["hours"] and row["prices"]["Ticket Prices"] and row["closure_notice"]
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["price_rows"], data["meta"]["hours_rows"])
