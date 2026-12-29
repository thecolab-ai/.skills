#!/usr/bin/env python3
"""Offline CLI contract and source checks."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures, workbook


def invoke(args, source, expected, final=cli.URL):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": (source, "", final)}
    with patch.object(cli.nzfetch, "fetch_bytes", **options) as fetch:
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
    raw = check_fixtures()
    args = ["2026", "--match", "sample b"]
    invoke(args, raw, 0, final=cli.URL + "/")
    invoke(args, raw, 6, final=cli.PAGE)
    result = invoke(args, raw, 0)
    assert result["meta"]["returned"] == 1 and result["meta"]["industry_average"] == "-0.01%"
    assert result["results"][0]["premium_change"] is None
    assert invoke(["1997"], raw, 0)["results"][1]["premium_change"] == "0.00%"
    invoke(["2027"], None, 2)
    invoke(["2026", "--match", " "], None, 2)
    invoke(["2026", "--match", "unknown"], raw, 2)
    invoke(["2026", "--page", "2"], None, 2)
    first = invoke(["2026", "--match", "Nūrses–and Midwives"],
                   workbook(first_name="Nurses &amp; Midwives"), 0)["results"][0]
    assert first["membership"] == "Open" and first["profit_status"] == "For-profit"
    assert first["insurer"] == "Nurses & Midwives*"
    # Substring searches can start or end inside a word.
    for term in ("and Care", "Care an", "nd Hospital", "Care & Hospital"):
        result = invoke(["2026", "--match", term], workbook(first_name="Island Care and Hospital"), 0)
        assert result["results"][0]["insurer"] == "Island Care and Hospital*"
    missing_name = workbook(first_name="")
    assert invoke(["2026"], missing_name, 0)["meta"]["skipped_count"] == 1
    invoke(["2026", "--match", "Sample A"], missing_name, 6)
    for broken in (b"", raw[:-50], workbook('r="AH1"', 'r="AI1"'), workbook('r="AH40"', 'r="AG40"'),
                   workbook('r="AH37" s="27"', 'r="AH37" s="0"')):
        invoke(args, broken, 6)
    for partial in (workbook('r="AH2" s="27"', 'r="AH2" s="0"'), workbook("5.121E-2", "5.121"),
                    workbook('r="AH2"', 'r="AG2"'), workbook('r="C2"', 'r="AI2"')):
        data = invoke(["2026"], partial, 0)
        meta = data["meta"]
        assert meta["partial"] and not meta["complete"] and meta["skipped_count"] == 1
        assert "row 2 (Demo 2*)" in meta["skipped"][0] and meta["total"] == 35 and meta["returned"] == 34
        assert invoke(args, partial, 0)["results"][0]["trading_as"] == "Sample B"
        assert invoke(["2026", "--match", "Sample A"], partial, 6)["meta"]["skipped"] == meta["skipped"]
    rows = cli.sheet(raw)
    del rows[4]
    rows[5]["B"] = rows[6]["B"]
    with patch.object(cli, "sheet", return_value=rows):
        meta = invoke(["2026"], raw, 0)["meta"]
        assert meta["returned"] == 32 and meta["skipped_count"] == 3
        assert "row 4" in meta["skipped"][0] and "Demo 6" in meta["skipped"][1]
    bad = workbook("5.121E-2", "5.121")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad, "", cli.URL)), \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        assert cli.main(args) == 0
    assert "1 skipped" in err.getvalue() and "Demo 2*" in err.getvalue()
    assert "Sample B" in out.getvalue() and "Open For-profit" in out.getvalue()
    invoke(args, workbook('r="AH3"', 'r="AG3"'), 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-health-premium-changes", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
