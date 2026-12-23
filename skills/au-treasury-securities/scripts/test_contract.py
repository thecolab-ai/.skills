#!/usr/bin/env python3
"""Offline CLI contract and AOFM table checks."""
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
        assert result["meta"]["source_url"].startswith(cli.BASE)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    pages = check_fixtures()
    page = pages["bonds"]
    args = ["bonds", "--isin", "au3tb0000135"]
    result = invoke(args, page, 0)
    assert result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
    assert result["meta"]["complete_page"] and not result["meta"]["older_than_14_days"]
    assert result["results"] == [dict(isin="AU3TB0000135", coupon_percent_pa="4.75", maturity="2027-04-21",
                                      face_value_aud_million=39400, term_sheet_url="https://www.aofm.gov.au/media/215")]
    assert invoke(["indexed"], pages["indexed"], 0)["meta"]["security_type"] == "Treasury Indexed Bonds"
    assert invoke(["notes"], pages["notes"], 0)["results"][0]["face_value_aud_million"] == 5500
    assert invoke(args, page.replace("December 2026", "October 2026"), 0)["meta"]["older_than_14_days"]
    invoke(["shares"], None, 2)
    invoke(["bonds", "--isin", "XX"], None, 2)
    invoke(["bonds", "--isin", "AU000XCLWAV1"], page, 2)
    for broken in ("", pages["indexed"], page + page, page.replace("ISIN", "Ticker"),
                   page.replace("million", "billion"), page.replace("39,400", "39.4"), page.replace("4.75%", ""),
                   page.replace("2026", "2030"), page.replace("2057", "2020"), page.split("</tbody>")[0],
                   page.replace("AU0000501256", "AU3TB0000135"), page.replace("/media/", "https://example.org/"),
                   page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["AOFM security tables", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
