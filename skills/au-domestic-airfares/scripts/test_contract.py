#!/usr/bin/env python3
"""Offline nominal fare lookup, coverage and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    page = data["html"].replace("December%202026", "February%202010").replace("December 2026", "February 2010")
    text = data["csv"]

    def probe(expected, *args, html=page, csv=text, failure=None):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=failure or [html, csv]), \
                redirect_stdout(io.StringIO()) as out:
            code = cli.main(["--month", "2010-02", "--city", "sydney", "--json", *args])
        result = json.loads(out.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert result["error"]["code"] == code and not result["results"]
        return result

    data = probe(0)
    assert data["meta"]["month_routes"] == data["meta"]["total"] == 2
    assert data["meta"]["source_url"].endswith("February%202010.csv")
    match = probe(0, "--other-city", "Adelaide")["results"]
    assert len(match) == 1 and match[0]["return_fare_aud"] == "264.5"
    probe(2, "--month", "2010-01", "--other-city", "Tamworth")
    probe(2, "--city", "Unknown")
    probe(2, "--month", "2010-03")
    probe(2, "--other-city", "Sydney")
    for bad in ("", page.replace("2010.csv", "2011.csv"), page.replace("2010", "2999"),
                page.replace("<html>", '<a rel="next">'), page.replace("</html>", "")):
        probe(6, html=bad)
    for bad in ("", text[:-1], text.replace("$Value,$Real", "$Real,$Value"),
                text.replace("264.5", ""), text.replace("264.5", "0"),
                text.replace("201002", "201001"), text.replace("Sydney - Tamworth", "Other"),
                text + text.splitlines(keepends=True)[-1], "".join(text.splitlines(keepends=True)[:2])):
        probe(6, csv=bad)
    probe(4, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, failure=[page, cli.nzfetch.FetchError("timeout")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
