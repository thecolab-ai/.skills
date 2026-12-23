#!/usr/bin/env python3
"""Exercise the job search CLI against a fixed NZ date and synthetic vacancies."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, SAMPLE, fixture

BODY = SAMPLE.read_text()


class FixedTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 25, tzinfo=tz)


def invoke(code, body=BODY, args=ARGS, error=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", FixedTime), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"]
    assert payload["meta"]["source_url"].startswith(cli.SEARCH)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_pages():
    fixture()
    page = invoke(0)
    assert "in_pg=20" in page["meta"]["source_url"] and page["meta"]["latest_data"] == "2026-12-23"
    assert page["meta"]["next_page"] is None
    more = BODY.replace("22 jobs", "42 jobs").replace("21 to 22 of 22", "41 to 42 of 42")
    assert invoke(0, more, [*ARGS[:-1], "3"])["meta"]["page"] == 3
    for bad in ("", BODY[:-12], BODY.replace("job_location", "region"), BODY.replace("2027", "2024"),
                BODY.replace("job_title", "name"), BODY.replace("21 to", "1 to"),
                BODY.replace("22 jobs", "23 jobs"), BODY.replace("analyst", "ignored"),
                BODY.replace("/jobs/", "https://example.invalid/"), BODY.replace("SELECTED", ""),
                BODY.replace("23-Dec-2026", "31-Dec-2026")):
        invoke(6, bad)
    invoke(2, args=["--location", "Atlantis"])
    invoke(2, args=["--keywords", " "])
    invoke(2, args=["--page", "0"])
    invoke(2, args=["--unknown"])
    invoke(2, '<p class="message">There are no jobs that match your search criteria.</p>', [])
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_pages()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
