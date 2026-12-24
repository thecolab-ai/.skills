#!/usr/bin/env python3
"""Check Betashares performance and costs."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = "\n".join(json.loads(sample.read_text())["lines"])

    def check(code="x123", body=page, failure=None):
        with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
                cli.nzfetch, "fetch_text", return_value=body, side_effect=failure):
            clock.now.return_value = cli.datetime(2026, 12, 23)
            return run(code)

    code, data = check()
    assert code == 0 and data["meta"]["source_count"] == 2 and data["meta"]["uncoded"] == 1
    assert data["meta"]["latest_data"] == "2026-11-30" and data["meta"]["cost_date"] is None
    row, = data["results"]
    assert row["code"] == "X123" and row["management_cost_pa"] == "0.60%"
    assert list(row["performance"].values()) == ["-2.0%", "0.0%", "2.3%", None, None]
    for term in ("", "NOPE", "X1", "X123.AX"):
        assert check(term)[0] == 2
    for bad in ("", page[:-10], page.replace("(2)", "(3)"),
                page.replace("2026", "2027"), page.replace("3 months", "3 weeks"),
                page.replace('data-metric="3y"', 'data-metric="1y"'), page.replace("2.3%", "NaN"),
                page.replace("0.60%", "-"), page.replace(">X123<", ">X987<"),
                page.replace("Example X123", "Unknown", 1), page.replace("annualised", "changed"),
                page.replace("</html>", '<a rel="next">Next</a></html>'),
                page.replace("</html>", "<a class='next' href='?page=2'>More</a></html>"),
                page.replace('data-shortcode=""', 'data-shortcode="X123"').replace("</th><td></td>", "</th><td>X123</td>")):
        assert check(body=bad)[0] == 6
    lines = page.splitlines()
    empty = "\n".join(lines[:3] + lines[5:]).replace("(2)", "(0)")
    code, data = check(body=empty)
    assert code == 0 and data["results"] == [] and "unknown" in data["meta"]["note"]
    for bad in (empty.replace("(0)", "(1)"), empty.replace("</table>", "</table><p>Unable to load funds</p>")):
        assert check(body=bad)[0] == 6
    assert check(failure=cli.nzfetch.Blocked("403"))[0] == 4
    assert check(failure=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, result = check(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert code == 4 and result["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: missing returns, dates, period labels and access failures")
    code, data = run("A200")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["meta"]["paging_complete"] and data["results"][0]["code"] == "A200"
    print("[PASS] live Betashares directory", data["meta"]["source_count"])
