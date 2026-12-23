#!/usr/bin/env python3
"""Offline DATA SA directory, workbook and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import TODAY, catalogue, fixtures, workbook


def invoke(code, body=None, suburb="NORWOOD", today=TODAY, error=None, size=None, url=None):
    package = catalogue()
    item = package["result"]["resources"][0]
    body = workbook() if body is None else body
    item.update(size=len(body) if size is None else size, url=url or item["url"])
    out = io.StringIO()
    with patch.object(cli, "datetime") as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", return_value=package, side_effect=error), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", item["url"])) as download:
        clock.now.return_value.date.return_value = today
        assert cli.main([suburb, "--json"]) == code, out.getvalue()
        if url:
            download.assert_not_called()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["results"][0]["current"]["median_aud"] == 2325000
    for name in ("", "Atlantis", "--unknown"):
        invoke(2, suburb=name)
    for bad in (b"", workbook()[:-50], workbook("Sales 3Q", "Sales 2Q"),
                workbook("2325000", "nil"), workbook("Suburb", "Town"),
                workbook("</ns0:row>", "")):
        invoke(6, body=bad)
    invoke(6, today=date(2027, 3, 1))
    invoke(6, today=date(2026, 9, 1))
    invoke(6, size=1)
    invoke(6, url="invalid")
    invoke(4, error=cli.nzfetch.Blocked("blocked"))
    invoke(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, error=limited)["error"]["retry_after"] == "45"
    report["checks"].extend(["quarter", "suburb", "unknown_values", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
