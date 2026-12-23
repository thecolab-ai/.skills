#!/usr/bin/env python3
"""Offline checks for fee periods, footnotes and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=("international",), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] in cli.URLS.values()
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    result = invoke(0)
    assert result["meta"]["paging_complete"] and result["meta"]["year"] == 2027
    annual, semester = result["results"]
    assert annual["points"] == 120 and annual["separate_services_fee"]["nzd_per_point"] == "9.50"
    assert semester["separate_services_fee"] is None and semester["estimate_low_nzd"] == "13000"
    assert invoke(0, ["international", "--programme", "abroad"])["meta"]["total"] == 1
    malformed = BODY.replace("Bachelor of Example", "Bachelor of Medicine example").replace(
        "NZ$40,000.00 - NZ$50,000.00", "NZ$88,88.00")
    row = invoke(0, body=malformed)["results"][0]
    assert row["estimate_low_nzd"] is None and row["warning"]
    cert = cli.estimate("Certificate in Health Sciences", "$0.00*", "domestic", "will have zero fees in 2026", {})
    assert cert["estimate_high_nzd"] is None and "2026" in cert["warning"]
    for old, new in (("</html>", ""), ("2027", "2029"), ("Estimated fees", "Fees"),
                     ("</tr>", ""), ("40,000", "60,000"), ("60 points", "90 points"),
                     ("NZ$", "US$"), ("per point", "per year"), ("2028-fees", "other")):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    for args in (["international", "--page", "2"], ["international", "--programme", "unknown"], ["other"]):
        invoke(2, args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
