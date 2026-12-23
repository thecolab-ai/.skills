#!/usr/bin/env python3
"""Check GDC notice timestamps, fields and source failures offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/notices.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, failure=None, now=datetime(2026, 12, 23)):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == meta["matched"] == 2
    assert meta["latest_data"] == "2026-12-18T15:36" and "unknown" in meta["note"]
    first, second = data["results"]
    assert first["review"] == "2027-01-20T00:00" and first["review_due_or_past"] is False
    assert run(now=datetime(2027, 1, 20))["results"][0]["review_due_or_past"] is True
    assert first["field"] is None and second["field"] == "3" and second["review"] is None
    assert second["notes"] == "Maintenance & repairs" and second["review_due_or_past"] is None
    assert run("--facility", "PARK")["results"] == [second]
    for args in (["--facility", "missing"], ["--facility", " "], ["--page", "2"]):
        run(*args, code=2)
    for page in ("", PAGE[:-10], PAGE.replace("<td>Closed</td>", ""), PAGE.replace("Updated", "Changed"),
                 PAGE.replace("3:36pm", "15:36"), PAGE.replace("Apr 2026", "Apr 2030"),
                 PAGE.replace("20 Jan", "32 Jan"), PAGE + '<a rel="next">', PAGE + PAGE,
                 PAGE.split("<tbody>")[0] + "<tbody></tbody></table></html>"):
        run(page=page, code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run(failure=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
