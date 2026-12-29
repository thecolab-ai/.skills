#!/usr/bin/env python3
"""Check displayed dates, complete conditions, coverage and failure paths."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def fixture_checks():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    a, b, c = sample["cards"]
    page = sample["header"] + a + b + c + "</html>"
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T15:15:00+00:00")
        import re
        fetch.return_value = re.sub(r'(data-drupal-facet-item-count=")\d+', r"\g<1>0", sample["header"]) + "</html>"
        listed = fetch.return_value
        # The source has no notice for an empty list, so zero areas is never an answer.
        for extra in ("", "<p>No results found</p>", "<p>Service unavailable</p>", "<div>", '<a class="next" href="/more">2</a>'):
            fetch.return_value = listed.replace("</html>", extra + "</html>")
            failed = cli.lookup([])
            assert failed["error"]["code"] == 6 and failed["results"] == [], extra
        fetch.return_value = page.replace("</html>", '<a class="next" href="/more">2</a></html>')
        assert cli.lookup([])["error"]["code"] == 6
        # An unreadable area could be the one asked for.
        fetch.return_value = page.replace("22405", "unknown")
        assert cli.lookup(["--search", "no area"])["error"]["code"] == 6
        fetch.return_value = page
        out = cli.lookup(["--json"])
        x, y, z = out["results"]
        assert out["meta"]["latest_data"] == "24 December 2026 - 2:03am"
        assert out["meta"]["published_counts"] == {"Open": 2, "Closed": 1} and not out["meta"]["partial"]
        assert x["zone"] == "Wonboyn Lake A" and x["displayed_date"] == "23/12/2026 - 1:45pm"
        assert not x["date_over_24h_before_update"] and not x["previous_reasons"]
        assert y["zone"] == "Big Bay" and y["listed_status"] == "Closed"
        assert y["date_over_24h_before_update"] and y["displayed_date"] == "19/12/2026 - 9:30am"
        assert len(y["reasons"]) == 1 and "sewage" in y["reasons"][0] and "11:45am" in y["reasons"][0]
        assert len(y["previous_reasons"]) == 2 and "rainfall" in y["previous_reasons"][0]
        assert z["classification"] == "Conditionally Restricted" and z["listed_status"] == "Open"
        assert "depuration" in z["reasons"][0]
        for term in ("hastings river", "22405", " big BAY "):
            assert cli.lookup(["--search", term])["results"] == [y]
        for term in ("", "2240", "no area"):
            assert cli.lookup(["--search", term])["error"]["code"] == 2
        for old, new in (("19/12/2026 -", "32/12/2026 -"), ("19/12/2026 -", "25/12/2026 -"),
                         ("Big Bay", "<s>Big Bay</s>"), (">Closed<", ">Open<"), ("22405", "unknown"),
                         ("Previous reasons/Conditions", "Other"), ("sqap-card__item", "other"),
                         ("Closed due", "<del>Closed</del> due"), ("sqap-classification", "sqap-other")):
            fetch.return_value = page.replace(b, b.replace(old, new))
            d = cli.lookup([])
            assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1, old
            assert d["results"] == [x, z]
        fetch.return_value = page.replace("22405", "22417")
        assert cli.lookup([])["results"] == [z]
        for bad in ("blocked", "", page[:-7], page.replace(b, ""), page.replace("Open", "Unknown"),
                    page.replace("2026 - 2:03am", "2027 - 2:03am"), '<a rel="next">' + page,
                    page.replace("last updated", "changed"), page.replace(a + b + c, "")):
            fetch.return_value = bad
            assert cli.lookup([])["error"]["code"] == 6
        fetch.return_value = page
        clock.now.return_value = datetime.fromisoformat("2026-12-25T01:00:00+00:00")
        meta = cli.lookup([])["meta"]
        assert meta["partial"] and meta["page_over_24h_old"]
        with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError()):
            assert cli.lookup([])["error"]["code"] == 3
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.lookup([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.lookup([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup([])["error"]["code"] == 5


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    from contract_test import audit_skill
    report = audit_skill(ROOT)
    fixture_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
