#!/usr/bin/env python3
"""Check trimmed public grant page and sitemap examples offline."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = "energy-performance-services-grant-nsw"
DETAIL = ["--program", PROGRAM, "--json"]
SEARCH = ["--keywords", "energy NSW", "--limit", "1", "--json"]


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    page, sitemap = sample["page"], sample["sitemap"]

    def run(data, args=DETAIL):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[data]) as fetch:
            result = cli.run(args)
            if fetch.called:
                assert fetch.call_args.kwargs["allowed_hosts"] == {"business.gov.au"}
            return result

    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(cli, "MIN_PROGRAMS", 3):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        result = run(page)
        row, = result["results"]
        assert row["published_status"] == "Open" and row["availability"] is None
        assert "Friday 30 April 2027" in row["application_notes"] and "days" not in row["application_notes"]
        assert "close earlier" in row["application_notes"] and "$50,000" in row["benefits"]
        assert row["audience"] == "NSW businesses with submetering hardware."
        assert result["meta"]["latest_data"] == "2026-12-10"
        print("[PASS] fixture benefits, dates, status and application caveats")

        first = run(sitemap, SEARCH)
        assert first["results"][0]["program"] == PROGRAM and first["meta"]["total"] == 2
        assert first["meta"]["partial"] and first["meta"]["next_offset"] == 1
        last = run(sitemap, SEARCH + ["--offset", "1"])
        assert last["results"][0]["program"] == "energy-savings-scheme-nsw"
        assert last["meta"]["paging_finished"] and last["meta"]["next_offset"] is None
        assert last["meta"]["latest_data"] == "2026-12-10T06:10:15+11:00"
        print("[PASS] fixture all URL words, source offsets and second page")

        for old, new in (("Who is this for?", "Applicant"), ("Open", "Unknown"), ("</html>", ""),
                         ("10 December 2026", "10 December 2040"), (PROGRAM, "other"),
                         ("date-value-desktop", "gone"), ("NSW businesses with submetering hardware.", "")):
            assert run(page.replace(old, new))["error"]["code"] == 6
        for bad in (sitemap[:-2], sitemap.replace("lastmod", "date"), sitemap.replace("2026", "2020"),
                    sitemap.replace("energy-savings-scheme-nsw", PROGRAM), "<html/>"):
            assert run(bad, SEARCH)["error"]["code"] == 6
        print("[PASS] fixture renamed headings, truncation, duplicate links, stale or missing dates")

        for args in (["--keywords", "missing"], SEARCH + ["--offset", "2"], ["--keywords", "  "],
                     ["--program", "../abc"], DETAIL + ["--limit", "2"], ["--program", "https://example.org"]):
            error = run(sitemap, args)
            assert not error["results"] and error["error"]["code"] == 2
        print("[PASS] fixture no match, bad program and invalid pagination")

        assert run(cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
        assert run(cli.nzfetch.FetchError("HTTP 503"))["error"]["code"] == 5
        error = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]
        assert error["code"] == 4 and error["retry_after"] == "15"
        print("[PASS] fixture blocked, unavailable and rate limited requests")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
