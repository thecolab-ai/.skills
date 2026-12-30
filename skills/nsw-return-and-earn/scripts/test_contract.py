#!/usr/bin/env python3
"""Offline tests for NSW map coverage, closure flags and split trading hours."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, fixture, page, response
from contract_test import audit_skill


def checks():
    fixture()
    day = SAMPLE["timetable"]["saturday"]
    site = dict(SAMPLE, timetable=dict.fromkeys(cli.DAYS, day))
    args = ["--search", "ALBURY"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response([site])) as fetch:
        for bad in ([], ["--postcode", "26X0"], ["--search", ""], args + ["--page", "0"]):
            assert cli.lookup(bad)["error"]["code"] == 2
        fetch.assert_not_called()
        assert not cli.lookup(args)["meta"]["partial"]
        assert cli.lookup(["--search", "Nowhere"])["error"]["code"] == 2
        assert cli.lookup(args + ["--page", "2"])["error"]["code"] == 2
        for address in ("Albury, NSW 2640", "Albury, 2640 NSW", "Town NSW 2640", "Town, NSW, 2640 (gate)"):
            assert cli.postcode(address) == "2640"
        assert cli.postcode("2640 Example Street") is None
        fetch.return_value = response([site], cli.URL + "/")
        assert cli.lookup(args)["results"]
        fetch.return_value = response([site], cli.URL.replace("/map", "/"))
        assert cli.lookup(args)["error"]["code"] == 6
        fetch.return_value = response([site, None])
        assert cli.lookup(["--search", "Nowhere"])["error"]["code"] == 6
        fetch.return_value = response([dict(site, slug=f"site-{i}") for i in range(11)] + [None])
        first = cli.lookup(args)["meta"]
        assert first["partial"] and first["skipped_count"] == 1 and first["next_page"] == 2
        last = cli.lookup(args + ["--page", "2"])["meta"]
        assert last["returned"] == 1 and last["total"] == 11 and last["next_page"] is None
        assert cli.regular(dict(day, isOpen=False)) == "Closed"
        split = dict(day, closeTime="2:00 pm", hasSecondPeriod=True,
                     secondPeriod=dict(openTime="5:00 pm", closeTime="9:00 pm"))
        assert cli.regular(split) == "7:00 am – 2:00 pm, 5:00 pm – 9:00 pm"
        damaged = dict(site, isTemporarilyClosed=True, features=None,
                       content=[dict(_type="block", children=[dict(_type="span", text="Holiday hours")])],
                       specialTradingHours=[dict(date="2026-10-05", isOpen=False, openHours=None)],
                       timetable=dict(site["timetable"], monday=dict(split, secondPeriod=None),
                                      friday=dict(split, closeTime="6:00 pm"), sunday=dict(day, isOpen=False)))
        fetch.return_value = response([damaged, dict(site, address="Place", slug="other")])
        doc = cli.lookup(["--postcode", "2640"])
        row, = doc["results"]
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert row["temporary_closure_flag"] and row["special_hours"][0]["hours"] == "Closed"
        assert row["notices"] == ["Holiday hours"] and row["regular_hours"]["sunday"] == "Closed"
        assert set(row["unknown"]) == {"features", "friday", "monday"}
        assert row["unverified_periods"] == {
            "monday": ["7:00 am – 2:00 pm", "unknown period"],
            "friday": ["7:00 am – 6:00 pm", "5:00 pm – 9:00 pm"]}
        listed = dict(site, redemptionPartnerTitle="Printed vouchers at ",
                      timetable=dict(site["timetable"], saturday=dict(day, closeTime="12:00 am"),
                                     sunday=dict(day, isOpen=False)),
                      specialTradingHours=[{"date": "invalid"}, {"date": "2026-10-05", "isOpen": False}])
        fetch.return_value = response([listed, dict(site, title="Bad link", slug="../other")])
        doc = cli.lookup(args)
        row, = doc["results"]
        assert row["unverified_periods"] == {"saturday": ["7:00 am – 12:00 am"]}
        assert row["regular_hours"]["saturday"] is None and row["regular_hours"]["sunday"] == "Closed"
        assert row["special_hours"] == [{"date": "2026-10-05", "hours": "Closed"}]
        assert row["skipped_special_hours_count"] == 1 and "invalid" in row["skipped_special_hours"][0]
        assert row["voucher_label"] == "Printed vouchers at" and row["voucher_redemption"] == "Woolworths"
        assert doc["meta"]["partial"] and "Bad link" in doc["meta"]["skipped"][0]
        fetch.return_value = response([site, dict(site, slug=" " + site["slug"])])
        assert cli.lookup(args)["error"]["code"] == 6
        incomplete = dict(split, closeTime=None, secondPeriod=dict(closeTime="9:00 pm"))
        fetch.return_value = response([dict(site, timetable=dict(site["timetable"], monday=incomplete))])
        row, = cli.lookup(args)["results"]
        assert row["regular_hours"]["monday"] is None
        assert row["unverified_periods"]["monday"] == ["7:00 am – unknown", "unknown – 9:00 pm"]
        fetch.return_value = ('<link rel = "alternate next" href="?page=2">' + page([site])).encode(), "text/html", cli.URL
        assert cli.lookup(args)["error"]["code"] == 6
        fetch.return_value = ("<!--" + page([site]) + "--></html>").encode(), "text/html", cli.URL
        assert cli.lookup(args)["error"]["code"] == 6
        for bad in ("", page([]), page([site, site]), page([None]), page([site])[:-9],
                    page([site]).replace("returnPoints", "points"), '<a rel="next">' + page([site])):
            fetch.return_value = bad.encode(), "text/html", cli.URL
            assert cli.lookup(args)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        assert cli.lookup(args)["error"]["retry_after"] == "45"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.lookup(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup(args)["error"]["code"] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("return_points")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
