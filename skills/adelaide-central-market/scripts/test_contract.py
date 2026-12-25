#!/usr/bin/env python3
"""Offline market directory, profile, paging and error checks."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import INDEX, PROFILE, SKILL, fixture


def invoke(*args, index=INDEX, profile=PROFILE, code=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, profile]), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    assert len(invoke()["results"]) == 2
    found = invoke("--category", "fruit")
    assert found["meta"]["total_indexed"] == 2 and found["meta"]["returned"] == 1
    assert found["results"] == invoke("--name", "SAMPLE")["results"]
    args = ("--trader", "test-cafe")
    data = invoke(*args)
    assert data["results"][0]["weekly_hours"]["Wednesday"] == "CLOSED"
    assert data["meta"]["latest_data"].startswith("2025-12") and "unknown" in data["meta"]["note"]
    straight = INDEX.replace("Test Cafe", "Test's Cafe")
    curly = PROFILE.replace("Test Cafe", "Test&#8217;s Cafe")
    assert invoke(*args, index=straight, profile=curly)["results"][0]["stall"] == "WR7"
    assert invoke("--name", "Test’s", index=straight)["results"][0]["slug"] == "test-cafe"
    button = next(line for line in PROFILE.splitlines() if ">STALL " in line)
    no_stall = PROFILE.replace(button, '<a class="button-sm">Cafes &amp; Eateries</a>')
    label = '<span class="button-sm">STALL Southern Roadway</span>'
    location = PROFILE.replace(button, label)
    assert invoke(*args, profile=location)["results"][0]["stall"] == "Southern Roadway"
    invoke(*args, profile=PROFILE.replace(button, label + button), code=6)
    row = invoke(*args, profile=no_stall)["results"][0]
    assert row["stall"] is None and len(row["weekly_hours"]) == 7
    invoke(*args, profile=PROFILE.replace(button, button * 2), code=6)
    for opt in ("--name", "--category", "--trader"):
        invoke(opt, " ", code=2)
        invoke(opt, "nonexistent", code=2)
    for bad in ("", INDEX[:-12], INDEX.replace("categories", "topics"), INDEX.replace("?pg=2", "?pg=3"),
                INDEX.replace("example/", "test-cafe/"), INDEX.replace("2025", "2099"),
                INDEX.replace("au/traders", "au.example/traders"), INDEX.replace("traders\":[", "other\":["),
                INDEX.replace("var acmaTraders = {", 'var acmaTraders = {"error": "Search index failed", '),
                INDEX.replace("</html>", "<p>Unable to load more listings</p></html>")):
        invoke(index=bad, code=6)
    for bad in ("", PROFILE[:-12], PROFILE.replace("TUESDAY", "MONDAY"), PROFILE.replace("WR7", ""),
                PROFILE.replace("Test Cafe", "Wrong"), PROFILE.replace("test-cafe", "other"),
                PROFILE.replace("<p>Sunday</p>", ""), PROFILE.replace("CLOSED", ""),
                PROFILE.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')):
        invoke(*args, profile=bad, code=6)
    invoke(index=cli.nzfetch.Blocked("403"), code=4)
    invoke(*args, profile=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(index=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
