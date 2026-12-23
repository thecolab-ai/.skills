#!/usr/bin/env python3
"""Offline register checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
SEARCH = ["search", "--address", "Lambton Quay"]
NOTICE = ["notice", "c2cbc2ac-a278-41d6-9be1-65d8ac1f6171"]


def check(args, source, expected=0):
    def fetch(url, **kwargs):
        if isinstance(source, Exception):
            raise source
        return source.encode(), "text/html", url

    stream = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", fetch), redirect_stdout(stream):
        code = cli.main([*args, "--json"])
    out = json.loads(stream.getvalue())
    assert code == expected, out
    assert out["meta"]["source_url"].startswith(cli.ROOT)
    assert out["meta"]["publisher"] == cli.OWNER and out["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert out["results"] == [] and out["error"]["code"] == expected
        return out["error"]
    assert out["meta"]["total"] == len(out["results"]) == 1
    assert out["meta"]["paging_complete"] and "Auckland" in str(out["meta"]["warnings"])
    return out["results"][0]


def check_fixtures():
    search = (FIXTURES / "search.html").read_text(encoding="utf-8")
    notice = (FIXTURES / "notice.html").read_text(encoding="utf-8")
    row = check(SEARCH, search)
    assert row["address"] == "138 Lambton Quay, Wellington Central, Wellington"
    assert row["building_id"] == NOTICE[1]
    assert check(SEARCH, search.replace("</a>", "<span>No image</span></a>")) == row
    info = check(NOTICE, notice)
    assert info["address"] == row["address"] and info["notice_id"] == "10242"
    assert info["notice_date"] == "2024-11-25" and info["seismic_work_deadline"] == "2038-12-05"
    assert info["extension_status"] == "Extension Granted" and info["priority_part_deadline"] is None
    assert info["earthquake_rating"] == "0% to less than 20%"
    assert cli.register_date("2038-12-04T11:00:00.0000000Z", "UserLocal") == "2038-12-05"
    assert cli.register_date("2038-06-04T11:00:00Z", "UserLocal") == "2038-06-04"
    assert check(NOTICE, notice.replace("2038-", "2021-"))["seismic_work_deadline"] == "2021-12-05"
    check(NOTICE, notice.replace("mbie_dateofnotice", "changed"), 6)
    check(NOTICE, notice.replace("2024-11", "2024-22"), 6)
    check(NOTICE, notice.replace(NOTICE[1], "different"), 6)
    check(SEARCH, search.replace("1 matching", "2 matching"), 6)
    check(SEARCH, search.replace("</html>", '<a rel="next">2</a></html>'), 6)
    check(SEARCH, search.replace("data-address", "other"), 6)
    check(SEARCH, search[:-12], 6)
    check(SEARCH, "<html><h2>No buildings in the register match your search criteria.</h2></html>", 2)
    check(SEARCH, "<html></html>", 6)
    check(["search", "--city", "  "], "", 2)
    check(["notice", "unknown"], "", 2)
    check(["search", "--unknown"], "", 2)
    check(SEARCH, cli.nzfetch.Blocked("blocked"), 4)
    check(NOTICE, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(SEARCH, limited, 4)["retry_after"] == "120"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("register fixtures and failure cases")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
