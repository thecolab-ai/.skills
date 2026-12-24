#!/usr/bin/env python3
"""Validate the calendar CLI offline, including stale, broken and ambiguous entries."""
import json
from unittest.mock import patch
import cli
from smoke_test import ITEMS, NOW, ROOT, check, page
from contract_test import audit_skill


def query(*args, source=page(ITEMS), code=0):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[source]):
        clock.now.return_value = NOW
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == []
    return data


def cases():
    check()
    m = query("--month", "2027-01")["meta"]
    assert m["month_unknown"] == ["The Seekers Mākete"] and m["partial"] and m["returned"] == 1
    assert query("--search", "performances")["meta"]["returned"] == 2
    assert query("--month", "2027-05", "--search", "great hall")["results"][0]["dates"] == []
    for args in (("--month", "2027-13"), ("--month", ""), ("--search", " "),
                 ("--search", "unknown"), ("--page", "2"), ("--search", "city", "--month", "2027-02")):
        query(*args, code=2)
    query("--search", "Mākete", "--month", "2027-01", code=6)
    for bad in ("", page([]), page(ITEMS)[:-10], page(ITEMS).replace(":count", ":page"),
                page(ITEMS).replace("</html>", "<a rel='next'></a></html>")):
        query(source=bad, code=6)
    for changed in (dict(endDate="20260101"), dict(endDate="20270230"), dict(dateType="New")):
        d = query(source=page([dict(ITEMS[1], **changed), ITEMS[0]]))
        assert d["meta"]["partial"] and d["results"][0]["date_state"] == "unknown"
        assert d["results"][1]["id"] == 2152
    for changed in (dict(title=None), dict(link="//example.invalid"), dict(priceType="Unknown")):
        d = query(source=page([dict(ITEMS[0], **changed), ITEMS[1]]))
        assert d["meta"]["skipped_count"] == 1 and "2152" in d["meta"]["skipped"][0]
    assert query(source=page(ITEMS + [ITEMS[0]]))["meta"]["skipped_count"] == 2
    old = dict(ITEMS[0], dates=["20251201"], dateDescription="Monday 1 December")
    assert query(source=page([old]))["results"][0]["date_state"] == "past"
    old["dateDescription"] = "Friday 1 December"
    assert query(source=page([old]))["results"][0]["date_state"] == "unknown"
    query(source=cli.nzfetch.FetchError("timeout"), code=5)
    query(source=cli.nzfetch.Blocked("403"), code=4)
    d = query(source=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert d["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import NZ, datetime
    assert datetime(2027, 1, 1, tzinfo=NZ).tzname() == "NZDT"
    assert datetime(2026, 7, 1, tzinfo=NZ).tzname() == "NZST"
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    cases()
    result = audit_skill(ROOT)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
