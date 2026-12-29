#!/usr/bin/env python3
"""Test seasonal directory, navigation and permit boundaries offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "camps.html").read_text()


def run(*args, expected=0, page=PAGE, failure=None, now=datetime(2026, 12, 24)):
    with patch.object(cli.nztime, "now", return_value=now), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    data = run()
    meta = data["meta"]
    assert meta["total"] == meta["returned"] == 2 and meta["latest_data"].endswith("+13:00")
    assert meta["permit"][-1] == "No refunds." and "Labour Weekend" in meta["period"][1]
    assert len(meta["rules"]) == 4 and meta["paging_complete"] and not meta["partial"]
    first, = run("--site", "LOISELS")["results"]
    second, = run("--site", "Waipirō", now=datetime(2027, 4, 30))["results"]
    assert first["camping_label"] == "Open" and second["camping_label"] == "Closed"
    assert first["url"] == cli.SOURCE + "/waihau-beach-loisels"
    for args in (("--site", " "), ("--site", "unlisted"), ("--page", "2")):
        run(*args, expected=2)
    assert "old" in run(page=PAGE.replace("2026", "2024", 1))["meta"]["notice"]
    for old, new in (("</html>", ""), ("2026", "2027"), ("No refunds", ""),
                     ("10m", ""), ("class=\"card\"", ""), ("waipiro-bay", "wrong"),
                     ("</html>", '<a rel="next">Next</a></html>'), ("chemical toilet", ""),
                     ("</html>", '<a href="?p=2" aria-label="Next page">2</a></html>')):
        assert old in PAGE
        run(page=PAGE.replace(old, new, 1), expected=6)
    for bad in ("", "Please sign in", PAGE + PAGE):
        run(page=bad, expected=6)
    for day in (datetime(2027, 5, 1), datetime(2027, 10, 21)):
        assert "Outside summer" in run(now=day)["meta"]["notice"]
    broken = PAGE.replace(">Closed<", "><")
    m = run(page=broken)["meta"]
    assert m["partial"] and m["skipped"] == ["Waipiro Bay"] and m["returned"] == 1
    run("--site", "Waipiro", page=broken, expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
