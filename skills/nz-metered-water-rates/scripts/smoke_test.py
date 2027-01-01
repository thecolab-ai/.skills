#!/usr/bin/env python3
"""Offline council schedule checks and one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(council, page, code=0, failure=None, final=None):
    def reply(url, **kwargs):
        return (page or "").encode(), "text/html", final or url

    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for name in ("tasman", "whangarei"):
        page = (FIXTURES / (name + ".html")).read_text(encoding="utf-8")
        data = invoke("Whangārei" if name == "whangarei" else name, page)
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows)
        if name == "tasman":
            assert m["latest_data"] == "2026-07-14" and m["rates_year"] == "2026/2027"
            assert [(r["supply"], r["nzd_per_m3"], r["service_charge_nzd"]) for r in rows] == [
                ("Urban metered except Motueka", "3.01", "112.00"), ("Motueka metered", "2.48", "218.00")]
            changes = [("except Motueka", "including Motueka"), ("14 Jul 2026", "14 Jul 2027"),
                       ("per meter", "per day")]
        else:
            assert invoke("Whanga\u0304rei", page)["results"] == rows
            assert m["latest_data"] == "2026-27" and "unspecified" in m["conditions"]
            assert rows == [{"supply": "Standard domestic", "nzd_per_m3": "3.90", "service_charge_nzd": "91.00"}]
            changes = [("Amount", "Previous"), ("$91.00", ""), ("$3.90", "$3.90</td><td>$1.00"),
                       ("GST inclusive", "GST exclusive"), ("standard domestic", "commercial")]
        for old, new in changes + [("2026", "2025"), ("2026", "2027"), ("<sup>3</sup>", "2")]:
            invoke(name, page.replace(old, new), 6)
        for bad in ("", page[:-12], page + '<a rel="next">',
                    page + '<a href="?page=2" rel="nofollow next">Next</a>', page + page):
            invoke(name, bad, 6)
    invoke("unknown", "", 2)
    invoke("tasman", "", 4, cli.nzfetch.Blocked("403"))
    invoke("tasman", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("tasman", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture council tables, fee years and errors")
    result = cli.lookup(["whangarei"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result, result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Whangārei water rates", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
