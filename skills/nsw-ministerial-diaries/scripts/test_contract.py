#!/usr/bin/env python3
"""Offline year selection, disclosure periods, repeated URLs and failure states."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import sample, check_fixture
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def invoke(argv, replies, expected=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", side_effect=replies) as fetch:
        code = cli.main(["find", *argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert all(call.args[0].startswith(cli.INDEX) for call in fetch.call_args_list)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_diaries():
    check_fixture()
    years, page = sample("years"), sample(2026)
    result = invoke(["--quarter", "2", "--portfolio", "treasurer"], [years, page])
    assert result["meta"]["total"] == 6 and result["meta"]["matched"] == 1
    assert result["meta"]["latest_data"] == "July to September 2026"
    assert result["results"][0]["period"] == "April to June 2026"
    shared = invoke(["--year", "2023", "--portfolio", "Treasurer"], [years, sample(2023)])
    assert shared["meta"]["matched"] == 3 and shared["meta"]["distinct_pdfs"] == 2
    miss = invoke(["--portfolio", "NoSuchPortfolio"], [years, page])
    assert miss["results"] == [] and miss["meta"]["matched"] == 0
    assert miss["meta"]["total"] == 6 and miss["meta"]["warnings"]
    absolute = years.replace('href="/', 'href="https://www.nsw.gov.au/', 1)
    assert invoke([], [absolute, page])["meta"]["year"] == 2026
    invoke([], [absolute.replace("www.nsw.gov.au", "example.org")], 6)
    invoke([], [years.replace("2026-ministers-diary-disclosures", "future-year")], 6)
    invoke([], [years.replace("2026 ministers", "2024 ministers")], 6)
    stale = "\n".join(line for line in years.splitlines() if "2023" in line or not line.startswith("<li>"))
    assert invoke([], [stale, sample(2023)])["meta"]["warnings"]
    invoke(["--quarter", "4"], [years, page], 2)
    invoke(["--year", "2010"], [years], 2)
    invoke(["--quarter", "5"], [], 2)
    invoke(["--portfolio", " "], [], 2)
    for malformed in ("", page[:-10], page.replace("July", "May"), page.replace("2026", "2022"),
                      page.replace("href=", "missing="), page.replace(".pdf", ".doc"),
                      page.replace("/sites/", "//example.org/sites/"), page.replace("<ul>", "<ol>"),
                      page.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke([], [years, malformed], 6)
    invoke([], [cli.nzfetch.Blocked("403")], 4)
    invoke([], [years, cli.nzfetch.FetchError("unavailable")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke([], [limited], 4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_diaries()
        report["checks"].append("Year links, shared disclosures, missing quarters, stale and blocked pages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
