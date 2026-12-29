#!/usr/bin/env python3
"""Offline CLI contract and RBA credit card checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected, now=datetime(2026, 12, 23)):
    options = {"side_effect": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"] in (cli.URL, cli.BREAKS)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            assert fetch.call_count == len(source)
        return result


def check():
    data, breaks = check_fixtures()
    result = invoke(["--month", "2025-11"], [data, breaks], 0)
    assert result["meta"]["latest_data"] == "2026-10" and result["meta"]["period_count"] == 12
    assert "personal cards" in result["meta"]["breaks"]["notices"][0]["series"]
    assert result["results"][0]["accruing_interest_aud_million"] == "19713.7"
    assert result["results"][1]["accounts_thousands"] == "726.0"
    assert invoke([], [data, breaks], 0)["meta"]["breaks"]["returned"] == 0
    invoke(["--month", "2026-13"], None, 2)
    invoke(["--month", "2026-11"], [data], 2)
    for bad in ("", data + data, data.rstrip()[:-2], data.replace("CCCCSBAIP", "CCCCSBAICO"),
                data.replace("30/09/2026", "31/08/2026"), data.split("31/10/2026")[0],
                data.replace("19003.0", "n.a."), data.replace("$ million", "$ billion"),
                data.replace("07-Dec-2026", "07-Sep-2026"), data.replace("07-Dec-2026", "07-Dec-2027"),
                data + "Next Page"):
        invoke([], [bad], 6)
    for bad in ("", breaks + breaks, breaks.replace("Series title", "Title"),
                breaks.replace("01/11/2025", "01/11/2035"), breaks.replace(",B,", ",X,")):
        invoke([], [data, bad], 6)
    assert "out of date" in invoke([], [data, breaks], 0, datetime(2027, 2, 1))["meta"]["scope"]
    invoke([], [cli.nzfetch.Blocked("blocked")], 4)
    invoke([], [data, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke([], [data, limited], 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-credit-card-balances", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
