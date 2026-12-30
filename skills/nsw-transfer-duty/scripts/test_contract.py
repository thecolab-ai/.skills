#!/usr/bin/env python3
"""Offline CLI contract and NSW duty checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli, "fetch", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"] in (cli.URL, cli.PAST)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    current, past = check_fixtures()
    args = ["current"]
    data = invoke(args, current, 0)
    assert data["meta"]["total"] == 7 and data["meta"]["financial_year"] == "2026-27"
    assert data["results"] == invoke(["2026-27"], current, 0)["results"]
    for label in ("2026/2027", "2026/27", "“2026–27”", "2026 — 2027", "Cūrrent"):
        assert data["results"] == invoke([label], current, 0)["results"]
    basis = ("<p>To determine your rate year, use:</p><ul><li>the contract date, or</li>"
             "<li>the date of transfer if there is no contract.</li></ul>")
    assert "contract date" in invoke(args, basis + current, 0)["meta"]["rate_year_basis"]
    assert "rate_year_basis" not in data["meta"]
    assert data["meta"]["source_url"] == cli.URL
    invoke(args, current + '<a href="?page=2" REL = "nofollow next">More</a>', 6)
    both = invoke(["2021-22"], past, 0)
    assert both["meta"]["source_url"] == cli.PAST
    assert [r["effective_from"] for r in both["results"] if r["kind"] == "premium"] == ["2021-07-01", "2022-02-01"]
    exception = invoke(["2023-24"], past, 0)["results"][0]["duty_rate"]
    assert "prior to 1 February 2024" in exception
    # Different date spellings must not silently overwrite a scale.
    block = past[past.index("<h3>"):past.index("</table>") + len("</table>")]
    premium = next(line for line in past.splitlines() if "<td> From 1 July 2023" in line)
    duplicate = past.replace(block, block + block.replace("1 July", "01 July").replace("$600 ", "$601 "))
    duplicate = duplicate.replace(premium, premium + premium.replace("1 July", "01 July"))
    invoke(["2023-24"], duplicate, 6)
    for malformed in ("2021--22", "2021–/22", "2021-22-", "current-"):
        invoke([malformed], None, 2)
    for value in ("2018-19", "2027-28", "2021-23", "2021/2122", "2021//22", "current/", "bad"):
        invoke([value], None, 2)
    for broken in ("", current + current, current.replace("2026/2027", "2025/2026", 1),
                   current.replace("Transfer duty rates", "Rate"), current.replace("$18,401", "$18,400"),
                   current.replace("$1,290,400", "missing", 1), current.replace("every $100", "every $10"),
                   "<html>" + current, "<!--" + current + "-->",
                   current.split("Premium rate")[0], current + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(["2021-22"], past.replace("February 2022", "February 2023", 1), 6)
    invoke(["2021-22"], past.replace("February 2022", "February 2023"), 6)
    for year, broken, label in [
            ("current", current.replace("minimum $420", ""), "2026-07-01 general $0 to $18,400"),
            ("current", current.replace("$3,870,400", "$3,871,400", 1), "2026-07-01 premium"),
            ("current", current.replace("<td> $625 plus $2.17 for every $100 over $18,400 </td>", ""),
             "2026-07-01 general $18,401 to $38,400"),
            ("2023–24", past.replace("Minimum duty of $410 prior to 1 February 2024", ""),
             "2023-07-01 general $0 to $16,400")]:
        partial = invoke([year], broken, 0)
        meta = partial["meta"]
        assert not meta["complete_page"] and "Incomplete schedule" in meta["scope"]
        assert meta["skipped_count"] == 1 and meta["skipped"] == [label]
        assert len(partial["results"]) == meta["returned"] == 6 and meta["total"] == 7
    unrelated = past.replace("Over $3,505,400", "unknown")
    assert invoke(["2021/22"], unrelated, 0)["results"] == both["results"]
    assert invoke(["2023-24"], unrelated, 0)["meta"]["skipped"] == ["2023-07-01 premium"]
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/#top")):
        assert cli.fetch(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/other")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["nsw-transfer-duty", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
