#!/usr/bin/env python3
"""Offline Northport checks for dates, columns, completeness and request errors."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def check(source, expected, *args, now=NOW, final=cli.URL):
    kwargs = ({"side_effect": source} if isinstance(source, Exception)
              else {"return_value": ((source or "").encode(), "text/html", final)})
    with patch.object(cli.nzfetch, "fetch_bytes", **kwargs) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return data


def checks():
    good = fixture()
    check(good, 6, final=cli.URL + "/archive")
    check(good, 0, final=cli.URL + "/")
    check(None, 2, "--vessel", " ")
    check(None, 2, "--section", "departed")
    check(None, 2, "--eta-date", "2026-02-29")
    check(good, 2, "--vessel", "missing")
    check(good, 2, "--eta-date", "2026-12-24")
    check(good, 0, "--vessel", "Sám’ple")
    data = check(good, 0, "--vessel", "SAMPLE")
    assert data["meta"]["listed"] == data["meta"]["total"] == 2
    assert data["meta"]["latest_data"] == "2027-01-04" and data["meta"]["timezone"] is None
    assert "UTC" in data["meta"]["warnings"][0]
    row, = check(good, 0, "--eta-date", "2027-01-02", "--section", "expected")["results"]
    assert row["cargo"] is None and row["eta"] == "2027-01-02T06:30"
    first, = check(good, 0, "--cargo", "‘Lōgs’", "--berth", "Sample–Wharf", "--etd-date", "2026-12-24")["results"]
    assert first["section"] == "In Port"
    check(good, 2, "--section", "expected", "--cargo", "logs")
    check(good, 2, "--section", "expected", "--berth", "Wharf")
    check(good, 2, "--etd-date", "2026-12-22")
    check(None, 2, "--etd-date", "2027-02-29")
    for option in ("--berth", "--cargo"):
        check(None, 2, option, "’ ")
    for broken in (good.replace("2026-12-22T04", "2026-12-22T07"), good.replace("<td>C</td>", ""),
                   good.replace("2026-12-24", "2026-12-21").replace("24/12", "21/12"),
                   good.replace("Logs", "L�gs")):
        partial = check(broken, 0)
        assert partial["results"] == [row]
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["listed"] == 2
        assert meta["skipped"][0]["vessel"] == "Sample Ship" and "In Port row 1" in meta["warnings"][-1]
        assert check(broken, 6, "--cargo", "logs")["meta"]["skipped"] == meta["skipped"]
        check(broken, 2, "--section", "expected", "--cargo", "logs")
    partial = check(good.replace("2027-01-02T06", "2027-01-02T07"), 0)
    assert partial["results"] == [first] and partial["meta"]["latest_data"] == "2026-12-24"
    missing = good.replace('<td><a href="/node/1">Sample Ship</a></td>', "")
    skip, = check(missing, 0)["meta"]["skipped"]
    assert skip["vessel"] is None and skip["row"] == 1
    check(good.replace("</html>", '<a REL = "next">More</a></html>'), 6)
    old = check(good, 0, now=NOW.replace(day=29))
    assert "stale" in old["meta"]["warnings"][-1]
    assert "stale" in check(good, 0, now=NOW.replace(year=2027))["meta"]["warnings"][-1]
    empty = good[:good.index("<tbody>") + 7] + good[good.index("</tbody>"):]
    check(empty, 6, "--section", "in-port")
    check(empty, 6, "--vessel", "missing")
    check(empty, 2, "--section", "expected", "--vessel", "missing")
    miss = check(good, 2, "--section", "in-port", "--eta-date", "2027-01-02")
    assert "In Port" in miss["error"]["message"] and "two published tables" not in miss["error"]["message"]
    assert check(empty, 0, "--section", "expected")["results"] == [row]
    assert "movements unknown" in check(empty, 0)["meta"]["warnings"][-1]
    unknown = empty.replace('<time datetime="2027-01-04T06:00:00Z">04/01/2027 - 06:00</time>', "")
    result = check(unknown, 0, "--section", "expected")
    assert result["meta"]["latest_data"] is None and result["results"][0]["etd"] is None
    # Client pagination does not limit the number of embedded rows.
    start = good.rindex("<tbody>") + len("<tbody>")
    extra = good[start:good.rindex("</tbody>")]
    full = good[:start] + "".join(extra.replace("Sample Ship", f"Test {i}") for i in range(26)) + good[start:]
    assert check(full, 0, "--section", "expected")["meta"]["total"] == 27
    assert check(full, 0, "--vessel", "Test 25")["results"][0]["vessel"] == "Test 25"
    for bad in ("", good[:-15], good + good, good.replace("ETA", "Arrival"), good.replace("Ship Name", ""),
                good.replace("Sample Ship", ""),
                good.replace("Expected Shipping", "In Port"), good.replace("<tr>", "<tr><td></td>"),
                good.replace("<tbody>", "<tbody>" + extra), good + '<a rel="next">Next</a>'):
        check(bad, 6)
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4)["error"]["retry_after"] == "120"


def check_empty_results():
    import re
    page = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", fixture(), flags=re.S)
    check(page, 6)
    check(page + "<a rel='next'>Next</a>", 6)


if __name__ == "__main__":
    check_empty_results()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["dates", "tables", "filters", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
