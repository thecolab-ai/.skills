#!/usr/bin/env python3
"""Offline behaviour tests for nz-bin-days. Addresses in fixtures are invented or civic buildings."""
from __future__ import annotations

import contextlib
import io
import json
import urllib.parse
from datetime import date
from pathlib import Path
from unittest import mock

import cli
from holidays import national_holidays

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SAMPLES = json.loads((FIXTURES / "source-samples.json").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 22)


def linz(address_id: int, number: str, road: str, suburb: str, town: str, council: str) -> dict:
    return {
        "attributes": {
            "address_id": address_id, "full_address": f"{number} {road}, {suburb}, {town}", "full_address_number": number,
            "full_road_name_ascii": road, "suburb_locality_ascii": suburb, "town_city_ascii": town,
            "territorial_authority": council, "territorial_authority_ascii": council,
        },
        "geometry": {"x": 176.0, "y": -38.0},
    }


class Web:
    """Answers requests from fixtures and records what was asked."""

    def __init__(self, addresses: list[dict], council: object = None, notice: object = None, edited: int | None = 1797811200000, **extra: object):
        self.addresses, self.council, self.notice, self.edited, self.extra = addresses, council, notice, edited, extra
        self.asked: list[tuple[str, dict]] = []

    def __call__(self, url: str, publisher: str, *, form: dict | None = None, as_json: bool = True, missing_text: str | None = None) -> object:
        self.asked.append((url, form or {}))
        if url.startswith(cli.LINZ_LAYER):
            return {"features": self.addresses}
        for part, answer in self.extra.items():
            if part in url:
                return answer
        if url.endswith("?f=json"):
            return {"editingInfo": {"dataLastEditDate": self.edited}} if self.edited else {}
        if not as_json and self.notice is not None:
            if isinstance(self.notice, Exception):
                raise self.notice
            return self.notice
        if isinstance(self.council, Exception):
            raise self.council
        if form is not None and url.endswith("/query"):
            return {"features": [{"attributes": row} for row in self.council]}
        return self.council


def run_cli(web: Web, *argv: str, today: date = TODAY) -> tuple[int, dict]:
    out = io.StringIO()
    with mock.patch.object(cli, "request", web), mock.patch.object(cli, "nz_today", lambda: today), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue())


def test_holiday_calendar() -> None:
    days = national_holidays(2026)
    assert days[date(2026, 12, 25)] == "Christmas Day" and days[date(2026, 12, 28)] == "Boxing Day (observed)"
    assert days[date(2026, 4, 3)] == "Good Friday" and days[date(2026, 4, 27)] == "Anzac Day (observed)"
    assert national_holidays(2027)[date(2027, 1, 4)] == "Day after New Year's Day (observed)"
    # 2022: Christmas fell on Sunday, so it is observed on Tuesday and Boxing Day stays on Monday.
    assert national_holidays(2022)[date(2022, 12, 27)] == "Christmas Day (observed)"
    assert national_holidays(2022)[date(2022, 12, 26)] == "Boxing Day"
    # 2038 has Easter Monday and Anzac Day together on Monday 26 April / Sunday 25 April.
    assert "Easter Monday and Anzac Day (observed)" == national_holidays(2038)[date(2038, 4, 26)]


def test_weekday_source_over_christmas_is_not_checked() -> None:
    web = Web([linz(1, "1", "Example Street", "Kelburn", "Masterton", "Masterton District")], [{"Rubbish": "Friday", "WheelieBin": "1", "GlassCrate": "2"}])
    code, body = run_cli(web, "next", "1 Example St, Masterton")
    record = body["results"][0]
    assert code == 0 and record["status"] == "holiday_not_checked", record
    entry = record["collections"][0]["dates"][0]
    assert entry == {"date": "2026-12-25", "weekday": "Friday", "basis": "next_regular_weekday", "public_holiday": "Christmas Day", "holiday_week": True}
    assert "not checked" in record["holiday_check"]["message"]
    assert any("week number" in w for w in record["warnings"])


def test_new_year_week_and_ordinary_week() -> None:
    address = [linz(1, "1", "Example Street", "Kelburn", "Masterton", "Masterton District")]
    row = [{"Rubbish": "Monday", "WheelieBin": "1", "GlassCrate": "2"}]
    _, body = run_cli(Web(address, row), "next", "1 Example Street", today=date(2026, 12, 29))
    entry = body["results"][0]["collections"][0]["dates"][0]
    assert entry["date"] == "2027-01-04" and entry["public_holiday"] == "Day after New Year's Day (observed)"
    assert body["results"][0]["status"] == "holiday_not_checked"
    _, body = run_cli(Web(address, row), "next", "1 Example Street", today=date(2026, 8, 12))
    assert body["results"][0]["status"] == "ok"
    assert body["results"][0]["holiday_check"]["status"] == "no_national_holiday_near"
    assert "holiday_week" not in body["results"][0]["collections"][0]["dates"][0]


def test_council_notice_is_quoted_beside_a_christmas_day_date() -> None:
    rows = [{"address": "1 Example Street RAGLAN", "collections": [{"collectionDay": "Friday", "collectionArea": "x", "nextDate": "2026-12-25T00:00:00"}]},
            {"address": "11 Example Street RAGLAN", "collections": []}]
    address = [linz(1, "1", "Example Street", "Raglan", "Raglan", "Waikato District")]
    _, body = run_cli(Web(address, rows, SAMPLES["waikato_notice_html"]), "next", "1 Example Street, Raglan")
    record = body["results"][0]
    assert len(record["collections"]) == 1 and record["collections"][0]["dates"][0]["public_holiday"] == "Christmas Day"
    assert record["holiday_check"]["status"] == "council_notice"
    assert "Friday 25 December 2026 will be completed Thursday 24 December 2026" in record["holiday_check"]["notice"]
    assert "Transfer stations" not in record["holiday_check"]["notice"]
    assert "holiday notice" in record["message"]


def test_another_town_never_answers_for_this_address() -> None:
    """Regression: the council lists 12 Great South Road only in Ngaruawahia, and Huntly got its day."""
    row = lambda place: {"address": f"12 Great South Road{place}", "collections": [{"collectionDay": "Tuesday", "nextDate": "2026-12-29T00:00:00"}]}  # noqa: E731
    address = [linz(1, "12", "Great South Road", "Huntly", "Huntly", "Waikato District")]
    code, body = run_cli(Web(address, [row(" NGARUAWAHIA")], "<p></p>"), "next", "12 Great South Road, Huntly")
    record = body["results"][0]
    assert code == 0 and record["status"] == "address_not_confirmed" and "collections" not in record, record
    assert "NGARUAWAHIA" in record["message"] and "Tuesday" not in json.dumps(record)
    for rows in ([row(" NGARUAWAHIA"), row(" HUNTLY")], [row(" NGARUAWAHIA"), row("")], [row(" HUNTLY 3700")], [row(" 3700")]):
        record = run_cli(Web(address, rows, "<p></p>"), "next", "12 Great South Road, Huntly")[1]["results"][0]
        assert len(record["collections"]) == 1 and "NGARUAWAHIA" not in json.dumps(record), record


def test_old_changed_or_blocked_notice_is_not_checked() -> None:
    address = [linz(1, "1", "Example Street", "Raglan", "Raglan", "Waikato District")]
    rows = [{"address": "1 Example Street RAGLAN", "collections": [{"collectionDay": "Friday", "nextDate": "2026-12-25T00:00:00"}]}]
    old = SAMPLES["waikato_notice_html"].replace("Friday 25 December 2026", "Thursday 25 December 2025")
    undated_old = "<p>There will be some changes to your weekly collection. Thursday 25 December moves.</p><h2>Transfer stations</h2>"
    blocked = cli.SourceError(4, "blocked", url="https://example.invalid", publisher="x")
    for notice in (old, undated_old, "<html>new layout</html>", blocked):
        _, body = run_cli(Web(address, rows, notice), "next", "1 Example Street")
        record = body["results"][0]
        assert record["status"] == "holiday_not_checked" and "notice" not in record["holiday_check"], notice


def test_hamilton_published_shift_is_marked() -> None:
    rows = [{"Address": "1 Example Street", "RedBin": "2027-01-02T00:00:00", "YellowBin": "2026-12-26T00:00:00", "CollectionWeek": 2, "CollectionDay": 5}]
    address = [linz(1, "1", "Example Street", "Nawton", "Hamilton", "Hamilton City")]
    _, body = run_cli(Web(address, rows, "<p>nothing</p>"), "next", "1 Example Street")
    red, yellow = body["results"][0]["collections"]
    assert red["regular_day"] == "Friday" and red["dates"][0]["weekday"] == "Saturday" and red["dates"][0]["differs_from_regular_day"]
    assert yellow["dates"][0]["date"] == "2026-12-26" and yellow["dates"][0]["basis"] == "published_by_council"
    assert run_cli(Web(address, None, "<p></p>"), "next", "1 Example Street")[1]["results"][0]["status"] == "no_collection_listed"


def test_rotorua_text_dates() -> None:
    address = [linz(1, "1", "Example Street", "Ngongotaha", "Rotorua", "Rotorua District")]
    _, body = run_cli(Web(address, [SAMPLES["rotorua_row"]], "<p></p>", edited=None), "next", "1 Example Street")
    dates = body["results"][0]["collections"][0]["dates"]
    assert [d["date"] for d in dates] == ["2026-12-24", "2027-01-01"]
    assert dates[1]["public_holiday"] == "New Year's Day" and dates[1]["council_text"] == "Rubbish and FOGO"
    changed = {**SAMPLES["rotorua_row"], "RubbishCollection1": "24 Dec: Recycling"}
    code, body = run_cli(Web(address, [changed]), "next", "1 Example Street")
    assert code == 6 and body["results"] == []


def test_past_published_date_is_out_of_date() -> None:
    address = [linz(1, "1", "Example Street", "Ngongotaha", "Rotorua", "Rotorua District")]
    _, body = run_cli(Web(address, [SAMPLES["rotorua_row"]], "<p></p>"), "next", "1 Example Street", today=date(2026, 12, 30))
    record = body["results"][0]
    assert record["status"] == "out_of_date" and record["collections"][0]["dates"][0]["already_past"]


def test_palmerston_north_week_text_expires() -> None:
    address = [linz(1, "32", "The Square", "Palmerston North", "Palmerston North", "Palmerston North City")]
    _, body = run_cli(Web(address, [SAMPLES["palmerston_north_row"]]), "next", "32 The Square, Palmerston North")
    bag, recycling = body["results"][0]["collections"]
    assert "this_week" not in bag and recycling["this_week"]["council_text"] == "Bin this week / Crate Next week"
    _, body = run_cli(Web(address, [SAMPLES["palmerston_north_row"]]), "next", "32 The Square", today=date(2026, 12, 28))
    week = body["results"][0]["collections"][1]["this_week"]
    assert week["status"] == "out_of_date" and week["council_text"] is None


def test_every_ambiguous_address_is_returned_and_none_looked_up() -> None:
    addresses = [linz(i, "10", "King Street", f"Suburb{i}", f"Town{i}", c) for i, c in enumerate(("Napier City", "Gore District", "Auckland"), 1)]
    addresses.append(linz(9, "10", "King Street North", "Mahora", "Hastings", "Hastings District"))
    for command in ("next", "lookup"):
        web = Web(addresses)
        code, body = run_cli(web, command, "10 King Street")
        assert code == 0 and {r["address_id"] for r in body["results"]} == {1, 2, 3}, body
        assert {r["status"] for r in body["results"]} == {"ambiguous_address"}
        assert len(web.asked) == 1
    _, body = run_cli(Web(addresses), "lookup", "10 King St, Town2")
    assert [r["address_id"] for r in body["results"]] == [2]
    _, body = run_cli(Web(addresses), "next", "10 King Street, Nowhere")
    assert {r["status"] for r in body["results"]} == {"near_match"} and len(body["results"]) == 3
    _, body = run_cli(Web(addresses), "lookup", "10 King Street North")
    assert [r["address_id"] for r in body["results"]] == [9]


def test_units_abbreviations_and_bad_input() -> None:
    flats = [linz(1, "1/10", "Mount Street", "Waitara", "Waitara", "New Plymouth District"), linz(2, "10A", "Mount Street", "Waitara", "Waitara", "New Plymouth District")]
    assert [r["address_id"] for r in run_cli(Web(flats), "lookup", "Unit 1, 10 Mt St, Waitara 4320")[1]["results"]] == [1]
    assert {r["status"] for r in run_cli(Web(flats), "lookup", "10 Mount Street, Waitara")[1]["results"]} == {"near_match"}
    for bad in (["next", "King Street"], ["next", "10"], ["next"], ["next", "10 King Street", "--address-id", "4"], ["lookup", "10 King Street"]):
        code, body = run_cli(Web([]), *bad)
        assert code == 2 and body["results"] == [] and body["error"]["type"] == "invalid_input", bad


def test_uncovered_and_other_skill_councils() -> None:
    _, body = run_cli(Web([linz(1, "1", "Example Street", "Gate Pa", "Tauranga", "Tauranga City")]), "next", "1 Example Street")
    assert body["results"][0]["status"] == "not_covered"
    _, body = run_cli(Web([linz(1, "1", "Example Street", "Ponsonby", "Auckland", "Auckland")]), "next", "1 Example Street")
    assert body["results"][0]["skill"] == "auckland-bin-schedule"


def test_empty_area_and_changed_layer() -> None:
    address = [linz(1, "1", "Example Street", "Kelburn", "Masterton", "Masterton District")]
    _, body = run_cli(Web(address, []), "next", "1 Example Street")
    assert body["results"][0]["status"] == "no_collection_listed" and body["results"][0]["collections"] == []
    code, body = run_cli(Web(address, [{"Rubbish_Day": "Friday"}]), "next", "1 Example Street")
    assert code == 6 and body["error"]["type"] == "schema_failure"
    for reply, expected in (({"error": {"code": 400}}, 6), ({"error": {"code": 500}}, 5), ({"features": [], "exceededTransferLimit": True}, 6), ([], 6)):
        with mock.patch.object(cli, "request", lambda *a, **k: reply):
            try:
                cli.arcgis_query("https://example.invalid/0", "x", ["a"], where="1=1")
            except cli.SourceError as exc:
                assert exc.code == expected
            else:
                raise AssertionError(reply)


def test_road_source_uses_only_the_named_road() -> None:
    rows = [{"TRASH_DAY": "Tuesday", "ROADNAME": "EXAMPLE STREET", "CollectionArea": "A", "Notes": "Still collected on public holidays"},
            {"TRASH_DAY": "Friday", "ROADNAME": "ORMOND ROAD", "CollectionArea": "A", "Notes": ""}]
    address = [linz(1, "1", "Example Street", "Whataupoko", "Gisborne", "Gisborne District")]
    _, body = run_cli(Web(address, rows, edited=1569000000000), "next", "1 Example Street")
    record = body["results"][0]
    assert [c["regular_day"] for c in record["collections"]] == ["Tuesday"]
    assert record["holiday_check"]["status"] == "council_note" and any("2019-09" in w for w in record["warnings"])


def test_napier_blank_property_is_not_no_collection() -> None:
    address = [linz(1, "1", "Example Street", "Marewa", "Napier", "Napier City")]
    search = [{"value": "1 Example Street (0001)", "valuation_id": "1", "sufi_id": "1", "ra_unique_id": "1"}]
    page = {"success": True, "html": SAMPLES["napier_html"]}
    code, body = run_cli(Web(address, page, "<p></p>", do_search=search), "next", "1 Example Street")
    assert code == 0 and [(c["what"], c["regular_day"]) for c in body["results"][0]["collections"]] == [("Rubbish collection", "Every Monday - Out by 7am"), ("Recycling collection", "Every Friday - Out by 7am")]
    assert "0001" not in json.dumps(body)
    blank = {"success": True, "html": SAMPLES["napier_html"].replace("1 Example Street", "").replace("Every Monday - Out by 7am", "No Collection")}
    code, _ = run_cli(Web(address, blank, "<p></p>", do_search=search), "next", "1 Example Street")
    assert code == 6


def test_western_bay_private_fields_stay_out() -> None:
    address = [linz(1, "1", "Example Street", "Waihi Beach", "Waihi Beach", "Western Bay of Plenty District")]
    pages = {"addressSearch2": SAMPLES["wbop_search_xml"], "addressInfo2": SAMPLES["wbop_info"]}
    code, body = run_cli(Web(address, notice="<p></p>", **pages), "next", "1 Example Street")
    text = json.dumps(body)
    assert code == 0 and body["results"][0]["collections"][0]["dates"][0]["date"] == "2026-12-25", body
    assert not any(word in text for word in ("Assisted", "Absentee", "LegalDesc", "RatingCategory", "00001*"))
    far = SAMPLES["wbop_info"].replace('"Lat":"-38.0"', '"Lat":"-37.0"')
    _, body = run_cli(Web(address, notice="<p></p>", addressSearch2=SAMPLES["wbop_search_xml"], addressInfo2=far), "next", "1 Example Street")
    assert body["results"][0]["status"] == "no_collection_listed"


def test_errors_never_repeat_the_address() -> None:
    secret = "https://api2.hcc.govt.nz/x?address_string=1+Secret+Street"
    for error, code in ((cli.nzfetch.FetchError(f"HTTP 500 from {secret}"), 5), (cli.nzfetch.Blocked(f"{secret} blocked"), 4), (cli.nzfetch.RateLimited(secret, retry_after="60"), 4), (cli.nzfetch.FetchError(f"invalid JSON from {secret}: x"), 6)):
        with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=error):
            try:
                cli.request(secret, "x")
            except cli.SourceError as exc:
                assert exc.code == code and "Secret" not in str(exc) + exc.url
            else:
                raise AssertionError("error swallowed")


def test_addresses_go_to_linz_in_the_request_body() -> None:
    web = Web([])
    run_cli(web, "next", "10 O'Neill Street; DROP")
    url, form = web.asked[0]
    assert "?" not in url and "10" in form["where"] and ";" not in form["where"]
    assert urllib.parse.urlsplit(url).query == ""


def run() -> int:
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    return len(tests)


if __name__ == "__main__":
    print(f"[PASS] {run()} offline tests")
