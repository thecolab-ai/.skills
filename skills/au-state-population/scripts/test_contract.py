#!/usr/bin/env python3
"""Offline CLI contract and ABS population checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.URL)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    page = check_fixtures()
    args = ["annual", "--state", "wa"]
    result = invoke(args, page + " Next Release 29/06/2027", 0)
    assert result["meta"]["latest_data"] == "2026-06-30"
    assert result["meta"]["next_release"] == "2027-03-18" and not result["meta"]["release_due"]
    assert result["meta"]["total"] == 8 and result["meta"]["returned"] == 1
    row, = result["results"]
    assert row["annual_change_percent"] == "2.1" and row["annual_change_thousands"] == "65.1"
    assert row["state"] == "Western Australia" and row["net_overseas_migration"] == 41677
    assert invoke(["annual"], page.replace("18/03/2027", "22/12/2026"), 0)["meta"]["release_due"]
    invoke(["annual", "--state", "AU"], None, 2)
    for broken in ("", "<html>denied</html>", page.replace("Births", "Newborns"), page + page,
                   page.replace("17/12/2026", "17/12/2030"), page.split("Interstate departures")[0],
                   page.replace("94,518", "np"), page.replace("33,578", "33,579", 1),
                   page.replace("94.2", "94.8"), page.replace("-19,488", "19,488"),
                   page.replace("June 2026", "March 2026", 1), page.replace(">ACT<", ">NSW<"),
                   page.replace("('000)", "(people)"), page + "pager__item--next"):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["ABS annual estimates", "component checks", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
