#!/usr/bin/env python3
"""Check all sections offline and read the complete schedule live."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def fixtures():
    def check(code, section=None, page=PAGE, failure=None):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
            data = cli.lookup(["--section", section] if section else [], date(2026, 12, 23))
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        return data

    data = check(0)
    assert data["meta"]["latest_data"] == "2026-09-14" and data["meta"]["total"] == 13
    assert not data["meta"]["partial"]
    assert check(0, "tier1")["results"][1]["fee_aud"] == "$250 plus late fee of $121"
    assert check(0, "tier2")["results"][2]["fee_aud"] == "$59 plus late fee of $46"
    assert "or $0 if fee was already paid" in check(0, "documents")["results"][1]["fee_aud"]
    for damaged in (PAGE.replace(" plus late fee of $36", ""), PAGE.replace("A12-T1", "A12-T2", 1),
                    PAGE.replace(" or $0", ""), PAGE.replace("$121", "$1�1"), PAGE.replace("$121", "$121.0")):
        x = check(0, page=damaged)
        assert x["meta"]["partial"] and x["meta"]["skipped_count"] == 1 and len(x["results"]) == 12
    late = "<tr><td>Lodge annual summary and other documents between"
    withdrawn = PAGE.replace(late, late.replace("<tr>", '<tr style="text-decoration:line-through">'))
    missing_day = PAGE.replace("between 1 day", "between day")
    for damaged in (withdrawn, missing_day, PAGE.replace("1 day to 1 month", "1 day to month")):
        x = check(0, page=damaged)
        assert x["meta"]["partial"] and x["meta"]["skipped_count"] == 1
        assert x["meta"]["skipped"][0]["row"] == 2 and len(x["results"]) == 12
    first = re.search(r"<tr><td>.*?</tr>", PAGE)[0]
    duplicate = PAGE.replace(first, first + first, 1)
    assert check(0, "other", duplicate)["meta"]["skipped_count"] == 2
    check(6, "registration", duplicate)
    check(2, "tier3")
    for bad in ("", PAGE[:-8], PAGE.replace("GST free", "plus GST", 1), PAGE + "<a rel='next'>",
                PAGE.replace("2026-09-14", "2026-06-30"), PAGE.replace("2026-09-14", "2026-12-24"),
                PAGE.replace("Tier 1", "Tier 2"), PAGE.replace(cli.PERIOD, "")):
        check(6, page=bad)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: conditions, tiers, dates, partial and network failures")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if code in (4, 5) else 1)
    assert data["results"] and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "skipped", data["meta"]["skipped_count"])
