#!/usr/bin/env python3
"""Offline checks for base scales and effective periods and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=(), body=BODY, error=None, final=cli.URL):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final),
                                          side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    result = invoke(0, ["trained", "--step", "9"])
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["meta"]["scale_scope"] is None
    with_scope = BODY.replace("– Trained Teachers</p>", "– Trained Teachers</p><p>First scope.</p>"
                             "<p>Unified Base Salary Scale for Trained Teachers:</p>").replace(
                                 "– Untrained Teachers</p>", "– Untrained Teachers</p><p>Second scope.</p>")
    assert invoke(0, ["trained"], with_scope)["meta"]["scale_scope"] == "First scope."
    assert invoke(0, ["untrained"], with_scope)["meta"]["scale_scope"] == "Second scope."
    invoke(2, ["trained", "--step", "-1"])
    assert result["results"][0]["annual_nzd"][1] == {"effective": "28 January 2026", "amount": 100368}
    assert invoke(0, ["untrained"])["meta"]["total"] == 10
    assert invoke(0, ["untrained", "--step", "u8"])["results"][0]["qualification_groups"] == "G2M"
    assert invoke(0, ["Untrāined", "--step", "‘U–8’"])["results"][0]["step"] == "U8"
    for scale, label, expected in (("trained", "“G3+”", ["2", "10"]), ("trained", "g3", ["1", "9"]),
                                   ("untrained", "G2", ["U1", "U8"]), ("untrained", "G2M", ["U8"])):
        data = invoke(0, [scale, "--group", label])
        assert [r["step"] for r in data["results"]] == expected and "explicitly" in data["meta"]["notice"]
    for label in ("G1", "G7", " ’ "):
        invoke(2, ["trained", "--group", label])
    invoke(2, ["trained", "--group", "G3", "--step", "1"])
    invoke(6, ["trained"], final=cli.URL + "?page=2")
    invoke(6, ["trained"], BODY.replace("</html>", '<a rel="nofollow next" href="?page=2">More</a></html>'))
    invoke(6, ["trained"], BODY.replace("</table>", "<td>$90,000</td></table>", 1))
    for old, new in (("</html>", ""), ("2025", "2099"), ("Qualification Groups", "Gross"), ("until", "from"),
                     ("4.1.3", "4.1.7"), ("</html>", "Under maintenance</html>"),
                     ("</html>", '<a rel="next"></a></html>')):
        invoke(6, ["trained"], BODY.replace(old, new))
    for old, new, step in (("$85,735", "$85,7", "U9"), ("$62,862", "", "1"),
                           ("G5E", "unknown", "4"), ("G5E", "G5+E", "4"), ("<td>$97,920</td>", "", "9")):
        bad = BODY.replace(old, new, 1)
        scale = "untrained" if step.startswith("U") else "trained"
        data = invoke(0, [scale], bad)
        assert len(data["results"]) == 9 and data["meta"]["partial"]
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0]["step"] == step
        assert invoke(0, ["trained", "--step", "10"], bad)["results"][0]["step"] == "10"
        invoke(6, [scale, "--step", step], bad)
    duplicates = invoke(0, ["untrained"], BODY.replace("U10", "U8"))
    assert duplicates["meta"]["skipped_count"] == 2 and len(duplicates["results"]) == 8
    invoke(6, ["trained", "--group", "G5E"], BODY.replace("G5E", "bad"))
    invoke(6, ["trained"], "")
    for args in (["trained", "--page", "2"], ["untrained", "--step", "1"], ["trained", "--step", "U1"],
                 ["other"], ["trained", "--step", "11"]):
        invoke(2, args)
    invoke(4, ["trained"], error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, ["trained"], error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, ["trained"], error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
