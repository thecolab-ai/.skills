#!/usr/bin/env python3
"""Offline checks on shortened real files, then one live site."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
import source

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*argv, code=0, change=None, page=None, fail=None, today=date(2026, 12, 30)):
    """Run the CLI on saved files. `change` edits every CSV, `page` the council page, `fail` maps a host to an error."""
    def fetch(url, **kw):
        assert kw["allowed_hosts"] == cli.HOSTS and kw["timeout"] == 10 and kw["same_page"]
        for host, error in (fail or {}).items():
            if host in url:
                raise error
        if url == cli.COUNCIL:
            body = (FIXTURES / "sites.html").read_text()
            return (page(body) if page else body).encode(), "text/html", url
        body = (FIXTURES / f"{url.removeprefix(cli.EXPORT)}.csv").read_text()
        return (change(body) if change else body).encode(), "application/octet-stream", url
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
    assert len(invoke("sites")["results"]) == 22
    data = invoke("latest", "rangitai")
    rows = {r["measurement"]: r for r in data["results"]}
    assert rows["E. coli"] == {"site_id": "SQ34846", "site": "Lake Rangitai", "sample_id": "20265760", "sample_date": "2026-09-14",
                               "sample_time": "14:30", "measurement": "E. coli", "value": "3", "number": 3.0, "qualifier": None,
                               "unit": "MPN/100mL"}
    limit = rows["Ammoniacal Nitrogen"]
    assert (limit["value"], limit["number"], limit["qualifier"]) == ("<0.010", None, "<") and rows["pH"]["unit"] is None
    assert data["meta"]["latest_data"] == "2026-09-14" and not data["meta"]["partial"]
    lagoon = invoke("latest", "Te Whanga", "--measure", "E. coli")
    assert {r["site_id"]: r["value"] for r in lagoon["results"]}["SQ34861"] == "<10" and len(lagoon["meta"]["source_urls"]) == 3


def main():
    check_fixtures()
    print("[PASS] saved files")
    data = cli.lookup(["latest", "SQ34829"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert "error" not in data and data["results"] and not data["meta"]["partial"], data
    print("[PASS] live", data["results"][0]["site"], data["meta"]["latest_data"], len(data["results"]), "measurements")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
