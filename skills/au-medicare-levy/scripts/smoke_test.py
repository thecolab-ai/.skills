#!/usr/bin/env python3
"""Check ATO Medicare levy reduction pages."""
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
    assert data["meta"]["source_url"] in cli.URLS.values() and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    pages = json.loads(sample.read_text())

    def check(kind, body=None, failure=None):
        with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
                cli.nzfetch, "fetch_text", return_value=pages.get(kind) if body is None else body, side_effect=failure):
            clock.now.return_value = cli.datetime(2026, 12, 23)
            return run(kind)

    code, data = check("single")
    assert code == 0 and data["meta"]["income_year"] == "2025-26" and data["meta"]["total"] == 2
    assert "$52,759" in data["meta"]["sapto_note"] and data["meta"]["latest_data"] == "2026-06-30"
    senior_single, other_single = data["results"]
    assert senior_single["upper_threshold_aud"] == 55335 and other_single["lower_threshold_aud"] == 28011
    code, data = check("family")
    assert code == 0 and data["meta"]["source_url"] == cli.URLS["family"]
    other, senior = data["results"]
    assert "reduces to zero" in data["meta"]["sapto_note"]
    assert senior["lower_threshold_aud"] == 61623 and other["upper_threshold_aud"] == 59047
    assert senior["upper_increase_per_dependent_child_aud"] == 5423
    assert other["lower_increase_per_dependent_child_aud"] == 4338
    assert check("other")[0] == 2
    for kind, page in pages.items():
        for bad in ("", page[:-10], page.replace("2026", "2027", 1), page.replace("2025", "2023"),
                    page.replace("</html>", '<a rel="next">Next</a></html>')):
            assert check(kind, bad)[0] == 6
        try:
            cli.parse(page, kind, cli.datetime(2027, 7, 1).date())
        except ValueError as exc:
            assert "stale" in str(exc)
        else:
            raise AssertionError("Accepted stale thresholds")
    for term, kept, omitted in (("$28,011", senior_single, other_single),
                                ("$35,013", senior_single, other_single),
                                ("$44,268", other_single, senior_single),
                                ("$55,335", other_single, senior_single)):
        changed = pages["single"].replace(term, "")
        code, data = check("single", changed)
        assert not code and data["results"] == [kept] and "$52,759" in data["meta"]["sapto_note"]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_categories"] == [omitted["category"]]
        assert meta["skipped"] == 1 and meta["returned"] == 1 and meta["total"] == 2
        with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
                cli.nzfetch, "fetch_text", return_value=changed), redirect_stdout(io.StringIO()) as buf:
            clock.now.return_value = cli.datetime(2026, 12, 23)
            assert cli.main(["single"]) == 0
            assert "Partial" in buf.getvalue() and omitted["category"] in buf.getvalue()
    assert check("single", pages["single"].replace("$28,011", "").replace("$44,268", ""))[0] == 6
    for term in ("note&nbsp;1", "Lower", "$52,759", "All other taxpayers"):
        assert check("single", pages["single"].replace(term, ""))[0] == 6
    for term in ("$47,238", "upper income threshold", "$4,338", "reduces to zero", "dependent child"):
        assert check("family", pages["family"].replace(term, ""))[0] == 6
    assert check("single", failure=cli.nzfetch.Blocked("403"))[0] == 4
    assert check("family", failure=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, result = check("family", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert code == 4 and result["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: years, thresholds, notes and access errors")
    code, data = run("family")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["meta"]["paging_complete"] and data["meta"]["income_year"]
    print("[PASS] live family thresholds", data["meta"]["income_year"])
