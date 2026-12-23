#!/usr/bin/env python3
"""Offline checks for the ECE directory."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/services.csv").read_bytes()


def invoke(*args, body=SAMPLE, stamp=None, size=None, error=None):
    stamp = stamp or datetime.now(cli.NZ).strftime("%d-%m-%Y-%H%M%S")
    url = cli.PREFIX + f"ecedirectory-{stamp}.csv"
    info = {"url": url, "id": cli.RESOURCE, "size": len(body) if size is None else size}
    with patch.object(cli.nzfetch, "fetch_json", return_value={"success": True, "result": info},
                      side_effect=error), patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url)):
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main([*args, "--json"])
        result = json.loads(out.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["publisher"]
        assert result["meta"]["source_url"] and result.get("error", {}).get("code", 0) == code
        if code:
            assert not result["results"]
        return result


def check_directory():
    filters = ("--city", "Taupō", "--type", "Te Kohanga Reo", "--limit", "1")
    first = invoke(*filters)
    assert first["meta"]["total"] == 2 and first["meta"]["next_offset"] == 1
    assert first["results"][0]["id"] == "40140" and not first["meta"]["complete"]
    second = invoke(*filters, "--offset", "1")
    assert second["meta"]["complete"] and second["meta"]["next_offset"] is None
    assert second["results"][0]["licensed_places"] == 15
    assert invoke("--name", "Waipahihi")["results"][0]["licensed_under_twos"] == 0
    quoted = SAMPLE.replace("Central Kids Kindergartens - Waipāhīhī".encode(), br'"Central \"Kids\""')
    assert invoke("--id", "5205", body=quoted)["results"][0]["name"] == 'Central "Kids"'
    blank = SAMPLE.replace(b"40,0\n", b",\n")
    assert invoke("--id", "5205", body=blank)["results"][0]["licensed_under_twos"] is None
    for args in [(), ("--id", "999"), ("--city", " "), ("--name", "missing"),
                 ("--type", "bogus"), ("--suburb", "Nukuhau", "--offset", "2"),
                 ("--limit", "0"), ("--twenty-hours", "maybe"), ("--bad",)]:
        assert invoke(*args)["error"]["code"] == 2
    for body in (b"", SAMPLE.splitlines()[0], SAMPLE.replace(b"Org_Type", b"Kind"),
                 SAMPLE[:-5], SAMPLE.replace(b"40140", b"40132"), SAMPLE.replace(b",40,", b",?,"),
                 b"<html>blocked</html>"):
        assert invoke("--id", "5205", body=body)["error"]["code"] == 6
    assert invoke("--id", "5205", size=len(SAMPLE)+1)["error"]["code"] == 6
    assert invoke("--id", "5205", stamp="01-01-2000-130000")["error"]["code"] == 6
    assert invoke("--id", "5205", error=cli.nzfetch.Blocked("wall"))["error"]["code"] == 4
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke("--id", "5205", error=limited)["error"]["retry_after"] == "120"
    assert invoke("--id", "5205", error=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5


if __name__ == "__main__":
    result = audit_skill(ROOT)
    check_directory()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
