#!/usr/bin/env python3
"""Check complete national data, exact names and error envelopes offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "datetime") as clock, \
            patch.object(cli.nzfetch, "fetch_text", side_effect=failure or [data["page"], data["csv"]]), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*(args or ("--postcode", "0200")), "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] in (cli.PAGE, cli.URL) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    assert probe(0, data)["results"][0]["postcode"] == "0200"
    assert probe(0, data, "--locality", "EXAMPLE", "--state", "qld")["meta"]["total"] == 2
    assert probe(0, data, "--locality", "Example")["meta"]["total"] == 9
    for option, value in (("--postcode", "200"), ("--postcode", "2345"), ("--locality", "Missing"),
                          ("--locality", " "), ("--locality", "Exam")):
        probe(2, data, option, value)
    probe(2, data, "--postcode", "2346", "--state", "X")
    for old, new in (("2026", "2024"), ("2026", "2028"), ("<b>10", "<b>9"), ("</html>", "")):
        probe(6, dict(data, page=data["page"].replace(old, new)))
    for old, new in (("locality", "renamed"), ("Removed", "Cancelled"), ("9,2346", "8,2346"),
                     ("2346", "246"), ("2346,Example,QLD", "2346,Example,NT")):
        probe(6, dict(data, csv=data["csv"].replace(old, new)))
    probe(6, dict(data, csv=data["csv"].split("9,2346")[0]))
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
