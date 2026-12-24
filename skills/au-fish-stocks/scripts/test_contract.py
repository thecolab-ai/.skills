#!/usr/bin/env python3
"""Offline assessment table and command checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(expected, page=SAMPLE, *extra):
    stream = io.StringIO()
    with redirect_stdout(stream), patch.object(cli.nzfetch, "fetch_text", return_value=page,
                                              side_effect=page if isinstance(page, Exception) else None):
        assert cli.main(["barramundi", "--json", *extra]) == expected
    data = json.loads(stream.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def cases():
    check_fixture()
    report = run(0)
    assert report["meta"]["paging_complete"] and report["meta"]["returned"] == 9
    assert "Historical" in report["meta"]["warning"]
    assert report["results"][5]["stock_status"] == "Undefined"
    run(2, SAMPLE, "--stock", "Nowhere")
    run(2, SAMPLE, "--stock", "  ")
    run(2, SAMPLE, "--page", "2")
    run(6, "")
    run(6, SAMPLE + '<a rel="next">')
    run(6, SAMPLE.replace("</html>", "<a class='next page-numbers' href='?p=2'>2</a></html>"))
    for old, new in (("Stock status", "Type"), ("June 2023", "July 2999"), ("2023", "2021"),
                     ("7 sustainable", "8 sustainable"), ("stocks (9)", "stocks (5)"),
                     ("species/barramundi", "species/other"), ("</html>", ""), ("<td>South-East Coast</td>", "")):
        assert old in SAMPLE, old
        run(6, SAMPLE.replace(old, new, 1))
    run(4, cli.nzfetch.Blocked("blocked"))
    run(5, cli.nzfetch.FetchError("timeout"))
    assert run(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["error"]["retry_after"] == "25"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
