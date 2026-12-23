#!/usr/bin/env python3
"""Offline recording, filtering and failure checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/songs.html").read_text(encoding="utf-8")


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "text/html", cli.SOURCE)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE)
    rows = data["results"]
    assert len(rows) == data["meta"]["page_total"] == 6 and data["meta"]["paging_complete"]
    assert "latest_data" not in data["meta"] and "Unknown" in data["meta"]["source_date"]
    assert rows[0]["section"] == "Dawn chorus" and rows[0]["duration_label"] == "01:58"
    assert rows[1]["duration_label"] == "00:1:57" and rows[1]["warning"]
    assert rows[4]["title"] == "Kea song" and rows[4]["notes"].startswith("Kea responding")
    row, = invoke(0, PAGE, "--query", "kaka")["results"]
    assert row["title"].startswith("Kākā:") and row["mp3_url"].endswith("north-island-kaka.mp3")
    result, = invoke(0, PAGE, "--query", "KĀKĀPŌ male")["results"]
    assert result["duration_label"] == "02:14"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    for query in ("", "??", "unknown bird", "tui"):
        invoke(2, PAGE, "--query", query)
    invoke(2, PAGE, "--page", "2")
    invoke(6, "")
    for old, new in (("</main>", ""), ("01:58", "01:78"), ("kea-song.mp3", "fantail-10.mp3"),
                     ("<br>", "<hr>"), ("<main>", '<main><a rel="next">Next</a>'),
                     ("/globalassets", "//other.invalid"), ("<p>", "<div>"), (".mp3", ".ogg")):
        invoke(6, PAGE.replace(old, new))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] name boundaries, macrons, ambiguous durations, truncation and failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
