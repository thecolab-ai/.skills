#!/usr/bin/env python3
"""Check weekly price queries and failure cases offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import COUNTS, SAMPLE, TODAY, check_fixture
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main(["prices", *args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] == cli.SOURCE_URL
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def check_cli():
    page = SAMPLE.read_text(encoding="utf-8")
    with patch.object(cli, "local_date", return_value=TODAY), patch.object(cli, "MINIMUM", COUNTS):
        data = invoke(page, 0, "--group", "grain", "--indicator", "WHEAT")
        assert data["meta"]["total_indicators"] == 4 and data["meta"]["paging_complete"]
        assert len(data["results"]) == 1 and data["results"][0]["latest_price"] == 390.5
        older = invoke(page.replace("16-Dec", "9-Dec"), 0)
        assert [row["stale"] for row in older["results"]] == [True, True, True, False]
        invoke(page, 2, "--group", "unknown")
        invoke(page, 2, "--indicator", "rice")
        invoke(page, 2, "--indicator", " ")
        invoke(page, 2, "--group", "grain", "--indicator", "cattle")
        for bad in ("", page.split("</table>")[0], page.replace("Previous Week", "Today"),
                    page.replace("390.5", "n/a"), page.replace("A$/t", "kg"),
                    page.replace("17 December", "10 December"), page.replace("16-Dec", "18-Dec"),
                    page.replace("Example wool", "Example milk"), page + '<a rel="next">',
                    page.replace("15%", "15"), page.split("Global Dairy")[0] + "</tbody></table>"):
            invoke(bad, 6)
        new_year = page.replace("17 December 2026", "1 January 2027").replace("16-Dec", "31-Dec")
        assert not cli.parse(new_year, date(2027, 1, 2))[1][0]["stale"]
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
