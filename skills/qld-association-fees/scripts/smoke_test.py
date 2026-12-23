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
    def check(code, section="associations", page=PAGE, failure=None):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
            data = cli.lookup([section], date(2026, 12, 23))
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        return data

    data = check(0)
    assert data["meta"]["latest_data"] == data["meta"]["effective_from"] == "2026-07-01"
    assert not data["meta"]["partial"] and data["meta"]["total"] == 8
    assert data["results"][0]["fee_lines"][0]["fee"] == "$66.40"
    link, late, cap, copies = check(0, "cooperatives")["results"]
    assert link["schedule_url"].endswith("3ca65d60-318b-4b75-ad62-438dc86a7c42") and link["fee_lines"] is None
    assert late["note"] and late["fee_lines"][1]["fee"] == "over 28 days late—$442.40"
    assert cap["fee_lines"][0]["fee"].endswith("maximum of $93.85")
    assert copies["fee_lines"][1]["fee"] == "$4.10 for each additional page"
    search = check(0, "partnerships")["results"][1]["fee_lines"]
    assert search[0]["fee"] == "no fee" and search[-1]["fee"] == "$27.15 per certificate"
    for damaged in (PAGE.replace("over 28", "over 2"), PAGE.replace(" per page", "", 1),
                    PAGE.replace(" per certificate", ""), PAGE.replace("$93.85", "$93."),
                    PAGE.replace("$66.40", "<del>$66.40</del>"), PAGE.replace("$4.10", "$4.�0"),
                    PAGE.replace(" (LLP)", ""), PAGE.replace("www.publications", "other")):
        x = check(0, page=damaged)
        assert x["meta"]["partial"] and x["meta"]["skipped_count"] == 1
        assert x["meta"]["skipped"][0]["activity"]
    title = "Submitting your annual return"
    withdrawn = PAGE.replace(title, f"<del>{title}</del>")
    waiver = PAGE.replace("</ul>", "</ul><p>Waived for small associations.</p>", 1)
    results = [check(0, page=page) for page in (withdrawn, waiver)]
    counts = [x["meta"]["skipped_count"] for x in results]
    assert counts == [1, 1], counts
    for result in results:
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["activity"] == title
        assert len(result["results"]) == 1 and result["results"][0]["fee_lines"][0]["fee"] == "$4.20 per page"
    first = re.search(r"<h3>.*?</ul>", PAGE)[0]
    duplicate = PAGE.replace(first, first + first, 1)
    assert check(0, page=duplicate)["meta"]["skipped_count"] == 2
    check(6, page=duplicate.replace("$4.20", ""))
    check(2, "other")
    for bad in ("", PAGE[:-8], PAGE + "<a rel='next'>", PAGE.replace("2026", "2025"),
                PAGE.replace("2026", "2027"), PAGE.replace("Co-operative fees", "Fees")):
        check(6, page=bad)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: conditions, units, dates, partial and network failures")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["associations", "--json"])
    data = json.loads(out.getvalue())
    if code:
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if code in (4, 5) else 1)
    assert data["results"] and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "skipped", data["meta"]["skipped_count"])
