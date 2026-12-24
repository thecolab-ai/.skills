#!/usr/bin/env python3
"""Check Medicare and PBS thresholds."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/medicare.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == (cli.PBS if "pbs" in args else cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, page=PAGE, failure=None, now=datetime(2026, 12, 23)):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    pbs = (ROOT / "tests/fixtures/pbs.html").read_text(encoding="utf-8")
    rows = test(0)["results"]
    assert len(rows) == 3 and rows[0]["amount_aud"] == "$594.40" and "gap" in rows[0]["counts"]
    assert rows[1]["amount_aud"] == "$2699.10" and "benefit caps" in rows[1]["benefit"]
    assert rows[2]["amount_aud"] == "$861.20" and "Part A" in rows[2]["group"]
    meds = test(0, "--scheme", "pbs", page=pbs)
    assert not meds["meta"]["partial"] and meds["meta"]["calendar_year"] == 2026
    concessional, general = meds["results"]
    assert concessional["amount_aud"] == "$277.20" and concessional["after_with_card"] == "be free"
    assert general["before"] == "up to $25.00" and general["after_with_card"] == "cost up to $7.70"
    assert general["amount_aud"] == "$1,748.20"
    for scheme, page, amount, remaining in (
            ("medicare", PAGE, "$594.40", rows[1:]), ("pbs", pbs, "$277.20", [general])):
        for replacement in (f'<span style="text-decoration:line-through">{amount}</span>', "N/A"):
            bad = test(0, "--scheme", scheme, page=page.replace(amount, replacement))
            assert bad["results"] == remaining and bad["meta"]["partial"]
            assert bad["meta"]["skipped_count"] == 1 and len(bad["meta"]["missing_groups"]) == 1
        spaced = test(0, "--scheme", scheme, page=page.replace(amount, amount + "&nbsp;"))
        assert not spaced["meta"]["partial"] and spaced["results"][0]["amount_aud"] == amount
    for tag in ("<table ", "<thead>", "<th ", "<tbody>"):
        test(6, page=PAGE.replace(tag, tag[:-1] + ' hidden="hidden"' + tag[-1], 1))
    test(6, "--scheme", "pbs", page=pbs.replace("<ul>", '<ul style="display:none">', 1))
    test(6, "--scheme", "pbs", page=pbs.replace("<p>On", '<p aria-hidden="true">On'))
    test(6, "--scheme", "pbs", page="<del>" + pbs + "</del>")
    test(6, page='<div style="visibility: hidden">' + PAGE + "</div>")
    test(2, "--scheme", "other")
    for scheme, page, label in (("medicare", PAGE, "2026 Medicare"), ("pbs", pbs, "January 2026,")):
        jan = datetime(2027, 1, 1, 0, 5)
        lag = test(0, "--scheme", scheme, page=page, now=jan)["meta"]
        assert lag["calendar_year"] == 2026 and "2027 thresholds unknown" in lag["notice"]
        test(0, "--scheme", scheme, page=page, now=datetime(2027, 2, 1))
        early = page.replace(label, label.replace("2026", "2027"))
        test(6, "--scheme", scheme, page=early)
        early = early.replace("2026-01-01", "2026-12-22").replace("updated: 1 January", "updated: 22 December")
        ahead = test(0, "--scheme", scheme, page=early)["meta"]
        assert ahead["calendar_year"] == 2027 and "not yet in effect" in ahead["notice"]
        current = test(0, "--scheme", scheme, page=early, now=jan)["meta"]
        assert current["calendar_year"] == 2027 and "unknown" not in current["notice"]
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>', PAGE.replace("Only verified", "All"),
                 PAGE.replace("2026 Medicare", "2028 Medicare"), PAGE.replace("Threshold amount", "Year"),
                 PAGE.replace("2026-01-01", "2025-01-01")):
        test(6, page=page)
    for old in ("$594.40", "100%", "gap amount"):
        broken = test(0, page=PAGE.replace(old, "unknown"))
        assert broken["meta"]["partial"] and broken["results"] == rows[1:]
    for old in ("$25.00", "$1,748.20", "cost up to $7.70", "general patients"):
        broken = test(0, "--scheme", "pbs", page=pbs.replace(old, "", 1))
        assert broken["meta"]["partial"] and broken["results"] == [concessional]
    test(6, "--scheme", "pbs", page=pbs.replace("PBS Safety Net card", "new card"))
    test(6, "--scheme", "pbs", page=pbs.replace("up to:", "exactly:"))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar years, notices, amounts, partial groups and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 3 and not data["meta"]["partial"]
        print("[PASS] live Medicare", data["meta"]["latest_data"], data["meta"]["returned"], "rows")
