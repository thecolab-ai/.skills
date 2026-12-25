#!/usr/bin/env python3
"""Check annual undertaking sections with synthetic content in source markup."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PARTS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = "".join(PARTS[k] for k in ("start", "joint", "single", "end"))
YEAR = ["--year", "2025"]


def run(page, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        data = cli.run([*YEAR, *args, "--json"])
        if fetch.called:
            assert fetch.call_args.kwargs["allowed_hosts"] == {"www.fairwork.gov.au"}
        return data


def fixtures():
    data = run(PAGE)
    first, last = data["results"]
    assert first["undertaking_month"] == "2026-01" and last["undertaking_month"] == "2025-07"
    assert first["summary"] == "More than $100 together."
    assert first["employer_heading"] == "Example & Sample"
    assert len(first["documents"]) == 2 and len(first["media_releases"]) == 1
    assert len(last["documents"]) == 1 and not last["media_releases"]
    assert data["meta"]["paging_finished"] and data["meta"]["latest_data"] == "2026-01-30"
    assert "NonCommercial" in data["meta"]["licence"]
    print("[PASS] fixture calendar rollover, joint documents and missing release")

    match = run(PAGE, "--name", " sample ")
    assert match["results"] == [first] and match["meta"]["annual_entries"] == 2
    for args in (["--year", "2021"], ["--year", "2099"], ["--name", ""], ["--name", "unknown"], ["--page", "2"]):
        assert run(PAGE, *args)["error"]["code"] == 2
    print("[PASS] fixture heading filter and invalid options")

    for old, new in (("2026-01-30", "2025-11-30"), ("2026-01-30", "2999-10-10"),
                     ("January 2026", "June 2025"), ("2025 to", "2024 to"), ("<h2>", "<h3>"),
                     ("</article>", ""), ("Date of undertaking", "Date"), ("</html>", ""),
                     ("test.pdf", "test.docx"), ("</a>", ""), ("</html>", '<a href="?page=2"></a></html>'),
                     ("</html>", "<a rel='next' href='/more'>2</a></html>"),
                     (PARTS["joint"], PARTS["single"])):
        assert run(PAGE.replace(old, new, 1))["error"]["code"] == 6, old
    assert run("")["error"]["code"] == 6
    print("[PASS] fixture stale, truncated, duplicate and changed pages")

    assert run(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(cli.nzfetch.RateLimited("429", retry_after="20"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "20"
    print("[PASS] fixture blocked, unavailable and rate limited")


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
