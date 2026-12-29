#!/usr/bin/env python3
"""Offline checks for ambiguous dates, changes to hours and partial coverage."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, fixture, page
from contract_test import audit_skill

WHEN = "2027-01-03"


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2027, 1, 3, 0, 15, tzinfo=tz)


def check(*args, html=page(), expected=0, failure=None):
    with patch.object(cli, "datetime", Fixed), patch.object(cli, "fetch", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def changed(extra=False, **fields):
    data = deepcopy(SAMPLE)
    rows = data["dreamworld"]["opening_hours"]["opening_hours"]
    if extra:
        rows.append(rows[0].copy())
    rows[-1].update(fields)
    return page(data)


def check_empty_listing():
    sample = deepcopy(SAMPLE)
    sample["dreamworld"]["opening_hours"]["opening_hours"] = []
    mixed = page(sample)
    sample["whitewaterWorld"]["opening_hours"]["opening_hours"] = []
    empty = page(sample)
    # Contradictory duplicates must not silently take the last value.
    field = r'\"isOpen\":true'
    assert field in page()
    result = check(WHEN, html=page().replace(field, r'\"isOpen\":false,' + field, 1))
    assert [r["park"] for r in result["results"]] == ["WhiteWater World"]
    assert result["meta"]["skipped_count"] == 1 and "repeated" in result["meta"]["skipped"][0]["reason"]
    # A bad daily record missing its park ID must not take down the other schedule.
    missing_id = page().replace(r'\"whichPark\":1,', "", 1)
    result = check(WHEN, html=missing_id.replace(field, field + "," + field, 1))
    assert [r["park"] for r in result["results"]] == ["WhiteWater World"]
    # A repeated date field must not let a conflicting record for the same day pass.
    date_field = r'\"theDate\":\"2027-01-03\"'
    for other in (date_field, date_field.replace("01-03", "01-04")):
        repeated = changed(True).replace(date_field, other + "," + date_field, 1)
        result = check(WHEN, html=repeated)
        assert [r["park"] for r in result["results"]] == ["WhiteWater World"]
        assert result["meta"]["skipped_count"] == 2
    # Repeated structural fields are still fatal.
    opening = r'\"opening_hours\":{'
    check(WHEN, html=page().replace(opening, r'\"opening_hours\":null,' + opening, 1), expected=6)
    park = r'\"dreamworld\":'
    check(WHEN, html=page().replace(park, park + "null," + park, 1), expected=6)
    zero = check(WHEN, html=empty)
    assert zero["results"] == [] and len(zero["meta"]["unknown"]) == 2
    assert "No hours listed" in zero["meta"]["note"]
    with patch.object(cli, "datetime", Fixed), patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([WHEN]) == 0 and "Opening status unknown" in out.getvalue()
    check(WHEN, html=empty.replace("</html>", "<p>Service unavailable</p></html>"), expected=6)
    expired = check(WHEN, html=changed(theDate="2027-01-02", day="Saturday"))
    assert [r["park"] for r in expired["results"]] == ["WhiteWater World"]
    assert "Expired" in expired["meta"]["skipped"][0]["reason"]
    result = check(WHEN, html=mixed)
    assert len(result["results"]) == 1 and "Dreamworld" in result["meta"]["note"]
    check(WHEN, html=empty.replace("opening_hours", "changed"), expected=6)


def check_redirects():
    url = cli.URL
    body = page()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url.removesuffix("/"))):
        assert cli.fetch(url) == body
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.URL + "archive/")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    assert check()["results"][0]["date"] == WHEN
    closed = dict(isOpen=False, openTime="00:00:00", closeTime="00:00:00", tradingHoursString="Closed")
    result = check(WHEN, html=changed(**closed))["results"][0]
    assert not result["scheduled_open"] and result["last_entry"] is None
    d = check(WHEN, "--through", "2027-01-04", html=changed(True, day="Monday", theDate="2027-01-04", **closed))
    assert d["meta"]["partial"] and d["meta"]["returned"] == 3
    assert d["meta"]["unknown"] == [dict(park="WhiteWater World", date="2027-01-04")]
    repeated = check(WHEN, html=changed(True))
    assert [row["park"] for row in repeated["results"]] == ["WhiteWater World"]
    assert repeated["meta"]["skipped_count"] == 2
    assert sorted(x["position"] for x in repeated["meta"]["skipped"]) == [1, 2]
    assert all(x["date"] == WHEN and x["park"] == "Dreamworld" for x in repeated["meta"]["skipped"])
    for bad in [changed(theDate="bad"), changed(day="Saturday"), changed(isOpen=False), changed(whichPark=2),
                changed(closeTime="18:00:00"), changed(tradingHoursString="9:15 AM until 8:00 PM (last entry 9:30 PM)"),
                changed(tradingHoursString=None), changed(tradingHoursString="\ufffd")]:
        d = check(WHEN, html=bad)
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert [r["park"] for r in d["results"]] == ["WhiteWater World"]
    for args in [("2027-02-29",), ("2038-01-01",), (WHEN, "--through", "2027-01-01"),
                 (WHEN, "--through", "2027-03-01"), ("--park", "Other")]:
        check(*args, expected=2)
    for bad in ["", page()[:-10], page().replace("opening_hours", "hours"), page().replace("2026-10", "2030-10"),
                page().replace("</html>", '<a rel = "nofollow NEXT" href="?page=2">More</a></html>'),
                page().replace("</html>", '<a rel="next">Next</a></html>'), page().replace("2027-01-03", "2021-01-03")]:
        check(WHEN, html=bad, expected=6)
    check(expected=4, failure=cli.nzfetch.Blocked("403"))
    check(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
