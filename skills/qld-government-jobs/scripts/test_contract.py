#!/usr/bin/env python3
"""Test SmartJobs identity, dates, missing advertisements and fetch failures."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def invoke(code, page=SAMPLE, ref="qld/710816/26", now=datetime(2026, 12, 23)):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as remote:
        clock.now.return_value = now
        assert cli.main([ref, "--json"]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert remote.call_args.args[0] == data["meta"]["source_url"] == cli.ROOT + "jobs/QLD-710816-26"
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["results"][0]["agency"] == "Queensland Corrective Services"
    invoke(0, now=datetime(2027, 1, 8))
    invoke(2, now=datetime(2027, 1, 9))
    invoke(6, now=datetime(2026, 12, 1))
    invoke(2, ref="QLD/../26")
    invoke(2, page="Continue to the job search")
    invoke(6, ref="QLD/000000/26")
    invoke(6, page="")
    invoke(6, page=SAMPLE + '<a rel="next">')
    for old in ("Senior Adviser", "Job ad reference", "QLD/710816/26", "Workplace Location",
                "</html>", "08-Jan-2027", "datePosted", "JobPosting", "AO6", "</td>"):
        invoke(6, page=SAMPLE.replace(old, "", 1))
    invoke(6, page=SAMPLE.replace("08-Jan-2027", "09-Jan-2027"))
    invoke(2, page=cli.nzfetch.FetchError("HTTP 404 absent"))
    invoke(4, page=cli.nzfetch.Blocked("403"))
    invoke(5, page=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["job_identity", "closing_dates", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
