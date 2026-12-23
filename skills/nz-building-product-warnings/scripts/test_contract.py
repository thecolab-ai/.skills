#!/usr/bin/env python3
"""Verify scope, notice linkage, dates and complete failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
INDEX, FOIL, LOOP = FIX


def check(pages, code=0, args=()):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["publisher"] == cli.OWNER
    assert meta["source_url"].startswith(cli.INDEX)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    return data


def check_fixtures():
    data = check(FIX)
    meta = data["meta"]
    assert meta["latest_data"] == "2025-10-02" and meta["source_url"] == cli.INDEX
    assert meta["total"] == meta["returned"] == 2 and meta["paging_complete"]
    foil, loop = data["results"]
    assert foil["kind"] == "ban" and foil["reference"] == "2016/001"
    assert foil["effective_from"] == "2016-07-01" and foil["building_code_clause"] == "G9 Electricity"
    assert loop["page_updated"] == "2018-04-03" and loop["reference"] == "2018/01"
    assert loop["kind"] == "warning" and "NZS 3101" in loop["scope"]
    assert loop["pdf_url"].endswith("/201801-loop-bar-warning.pdf")
    for old, new in (("2025", "2999"), ("<li>", "<p>"), ("</ul>", "</ul><ul></ul>"),
                     (cli.HEADING, "Past notices"), ("Ban on", "Warning on"), ("</html>", "")):
        check([INDEX.replace(old, new)], 6)
    check([""], 6)
    check([INDEX, LOOP], 6)
    for old, new in (("B1", ""), ("2018/01", "2016/001"), ("2018.", "2999."),
                     ("Loop bar warning</span>", "Other</span>"), (".pdf", ".doc"), ("</html>", "")):
        check([INDEX, FOIL, LOOP.replace(old, new)], 6)
    check([], 2, ["--page", "2"])
    check([], 2, ["unknown"])
    check([INDEX, cli.nzfetch.Blocked("blocked")], 4)
    check([INDEX, FOIL, cli.nzfetch.FetchError("unavailable")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert check([INDEX, FOIL, limited], 4)["retry_after"] == "60"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("notice scope, references, dates and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
