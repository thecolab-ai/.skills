#!/usr/bin/env python3
"""Exercise table structure with invented fees and check the live driver page."""
import html
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def fixture():
    values = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    fees = "The issue fee is waived. A reissue is different. Drivers can be re-tested."
    for title, labels, amounts in zip(cli.TITLES, cli.EXPECTED["learner"], [values["new"], values["renewal"]]):
        fees += f"<table><caption>{title}</caption><tr><th>Type</th><th>Amount</th></tr>"
        fees += "".join(f"<tr><td>{label}</td><td>{amount}</td></tr>" for label, amount in zip(labels, amounts))
        fees += "</table>"
    tests = ("<table><caption>Car licence tests</caption><tr><th>Test</th>"
             "<th>Requirements</th><th>Amount</th></tr>")
    for label, rows in zip(cli.TESTS, values["tests"]):
        name = f'<td rowspan="{len(rows)}">{label}</td>'
        for req, amount in rows:
            tests += f"<tr>{name}<td>{req}</td><td>{amount}</td></tr>"
            name = ""
    tests += "</table>If you cancel your test check the terms."
    page = ""
    for body in (fees, tests):
        obj = {"text": {"repo:modifyDate": values["modified"], "xdm:text": body}}
        page += f'<div data-cmp-data-layer="{html.escape(json.dumps(obj))}">{body}</div>'
    return page + "</html>"


def exercise_fixtures():
    source = fixture()

    def run(code, kind="learner", data=source, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error), redirect_stdout(output):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main(["--json", kind]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z")
        if kind in cli.URLS:
            assert result["meta"]["source_url"] == cli.URLS[kind]
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    data = run(0)
    assert data["meta"]["total"] == 19 and data["meta"]["latest_data"] == "2026-07-02T03:04:05Z"
    assert data["results"][7]["item"] == "Car Learner Permit Test - online"
    assert data["results"][7]["amount"] == "$11.10" and data["results"][-1]["amount"] == "$42.30"
    run(2, "unknown")
    run(5, "full", error=cli.nzfetch.FetchError("timeout"))
    for bad in ("", source[:-10], source.replace("11.10", "15.00", 1), source.replace("2026", "2020"),
                source.replace("Amount", "Amount due"), source.replace("11.10", ""), source + source,
                source.replace("rowspan", "other"), source.replace("</html>", '<a rel="next"></a></html>')):
        run(6, data=bad)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"

    paragraph = ("<p>If you had no demerit points you may get a discount on your next renewal. "
                 "The <a>scheme</a> covers all ages with car, motorcycle or heavy vehicle licences.</p>")
    assert cli.discount_note(paragraph + "<p>Other text.</p>") == cli.clean(paragraph)
    try:
        cli.discount_note(paragraph.split(" The")[0] + "</p>")
    except ValueError:
        pass
    else:
        raise AssertionError("missing discount scope")


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup("full")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        print("[PASS] full licence", data["meta"]["total"], "fees")
