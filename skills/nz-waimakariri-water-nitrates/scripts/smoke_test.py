#!/usr/bin/env python3
"""Offline checks on real samples, sent in two pages, then one live supply."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
import source

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/samples.json"


def invoke(*argv, code=0, change=None, fail=None, reply=None, today=date(2026, 12, 30)):
    """Run the CLI on the saved samples. `change` edits the rows; `reply` replaces a whole answer."""
    rows = json.loads(FIXTURE.read_text())["features"]
    if change:
        change(rows)

    def fetch(url, **kw):
        query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        assert url.startswith(f"{cli.SERVICE}/2/query?") and kw["allowed_hosts"] == cli.HOSTS and kw["timeout"] == 10
        if fail:
            raise fail
        if reply is not None:
            return reply, "application/json", url
        at = int(query["resultOffset"])
        half = 60
        page = {"features": rows[at * half // 1000:][:half]}
        if len(rows) > at * half // 1000 + half:
            page["exceededTransferLimit"] = True
        return json.dumps(page).encode(), "application/json", url
    out = io.StringIO()
    with patch.object(source.nzfetch, "fetch_bytes", fetch), patch.object(cli, "today", lambda: today), \
            redirect_stdout(out), redirect_stderr(out):
        result = cli.main([*argv, "--json"])
        text = cli.main(list(argv))
    assert result == text == code, (result, text, out.getvalue()[:2000])
    data, _ = json.JSONDecoder().raw_decode(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixtures():
    assert len(json.loads(FIXTURE.read_text())["features"]) > 60  # so two pages are read
    data = invoke("latest", "rangiora")
    assert {r["sampling_place"]: (r["sample_date"], r["value"]) for r in data["results"]} == {
        "South Belt Water Treatment Plant": ("2026-11-10", 0.95), "Smith Street Bore 3 (c)": ("2026-11-03", 0.76),
        "Smith Street Bore 5": ("2026-11-03", 0.04), "Smith Street Bore 6": ("2026-11-03", 1.14)}
    first = data["results"][0]
    assert (first["measured"], first["unit"], first["mav_listed_by_council"]) == ("Nitrate-N", "g/m3", 11.3)
    assert data["meta"]["latest_data"] == "2026-11-10" and not data["meta"]["partial"]
    both = invoke("history", "Garrymere", "--from", "2026-08-01", "--to", "2026-08-31")["results"]
    assert sorted(r["value"] for r in both) == [0.48, 4.4]
    assert len(invoke("schemes")["results"]) == 6


def main():
    check_fixtures()
    print("[PASS] saved samples")
    data = cli.lookup(["latest", "Rangiora"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert "error" not in data and data["results"] and data["results"][0]["unit"], data
    print("[PASS] live", data["results"][0]["sampling_place"], data["results"][0]["sample_date"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
