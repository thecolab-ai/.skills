#!/usr/bin/env python3
"""Check ATO Division 7A benchmark rates."""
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
    page = json.loads(sample.read_text())["page"]

    def check(*args, body=page, failure=None, year=2026):
        with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
                cli, "fetch_text", return_value=body, side_effect=failure):
            clock.now.return_value = cli.datetime(year, 7, 1)
            return run(*args)

    code, data = check()
    url = cli.URL
    alternate = url + "/"
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (page.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            result = cli.lookup([])
        assert result.get("error", {}).get("code", 0) == expected, result

    assert not code and data["meta"]["latest_data"] == "2026-07-01"
    assert data["meta"]["total"] == 6 and not data["meta"]["partial"]
    assert [r["benchmark_rate"] for r in data["results"]] == [
        "8.77%", "8.37%", "8.77%", "8.27%", "4.77%", "4.52%"]
    assert data["results"][-1]["rba_publication_date"] == "2021-06-02"
    assert check("2026")[1]["results"] == data["results"][1:2]
    for year in ("", "2026-28", "2021", "2028", "ALL"):
        assert check(year)[0] == 2
    assert check(body=page.replace('</html>', '<a href="?page=2">Next</a></html>'))[0] == 6
    for bad in ("", page[:-10], page.replace("ATO reference", "ATO"), page.replace("2024</p>", "2023</p>"),
                page.replace("1 July 2026", "5 July 2026"), page + 'rel = "alternate next"', page.replace("private", "listed")):
        assert check(body=bad)[0] == 6
    for tag in ("del", "s", "strike", 'span style="text-decoration:line-through"'):
        changed = page.replace("8.37%", f"<{tag}>8.37%</{tag.split()[0]}>")
        changed = changed.replace("</html>", "<script>'<del>8.37%</del>'</script></html>")
        code, result = check("2027", body=changed)
        assert not code and result["meta"]["skipped_years"] == [2026]
        assert result["results"][0]["benchmark_rate"] == "8.77%"
        assert check("2026", body=changed)[0] == 6
    assert check(body=page.replace("<table>", "<del><table>").replace("</table>", "</table></del>"))[0] == 6
    for term in ("8.37%", "6&nbsp;June 2025", "8.37"):
        bad = page.replace(term, "")
        code, result = check(body=bad)
        assert not code and result["meta"]["partial"] and result["meta"]["returned"] == 5
        assert result["meta"]["skipped_years"] == [2026]
        assert check("2026", body=bad)[0] == 6
    assert check(year=2027)[0] == 0
    assert check(failure=cli.nzfetch.Blocked("403"))[0] == 4
    assert check(failure=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, result = check(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert code == 4 and result["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: years, rates, reference dates and access errors")
    code, data = run()
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["meta"]["paging_complete"] and data["results"]
    print("[PASS] live benchmark rates", data["meta"]["returned"])
