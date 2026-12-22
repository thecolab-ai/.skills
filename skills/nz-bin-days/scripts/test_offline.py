#!/usr/bin/env python3
"""Offline behaviour tests for nz-bin-days. Addresses in fixtures are invented or civic buildings."""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import re
import urllib.error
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
            "address_lifecycle": "Current",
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
        if url.startswith(cli.HAWKES_BAY_PROPERTIES):
            return {"features": [{"attributes": {"PropertyAddress": a, "LegalDescription": d}} for a, d in self.extra.get("map", [])]}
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
    # A row with no place cannot be told apart from another town's row, unless LINZ shows which address that one is.
    assert run_cli(Web(address, [row(" NGARUAWAHIA"), row("")], "<p></p>"), "next", "12 Great South Road, Huntly")[1]["results"][0]["status"] == "address_not_confirmed"
    both = [*address, linz(2, "12", "Great South Road", "Ngaruawahia", "Ngaruawahia", "Waikato District")]
    assert len(run_cli(Web(both, [row(" NGARUAWAHIA"), row("")], "<p></p>"), "next", "12 Great South Road, Huntly")[1]["results"][0]["collections"]) == 1
    for rows in ([row(" NGARUAWAHIA"), row(" HUNTLY")], [row(" HUNTLY 3700")], [row(" 3700")]):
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
    # Regression: only a flat was listed, and the answer was that nothing is collected at number 1.
    for text in ("2/1 Example Street Nawton", "1A Example Street Nawton", "1-3 Example Street Nawton"):
        flat = run_cli(Web(address, [{**rows[0], "Address": text}], "<p></p>"), "next", "1 Example Street")[1]["results"][0]
        assert flat["status"] == "address_not_confirmed" and text in flat["message"], flat
    for text in ("12 Example Street Nawton", "1 Example Street North Nawton", "1/12 Example Street Nawton"):
        assert run_cli(Web(address, [{**rows[0], "Address": text}], "<p></p>"), "next", "1 Example Street")[1]["results"][0]["status"] == "no_collection_listed", text
    elsewhere = [{**rows[0], "Address": "1 Example Street Ngaruawahia"}]
    assert run_cli(Web(address, elsewhere, "<p></p>"), "next", "1 Example Street")[1]["results"][0]["status"] == "address_not_confirmed"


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
    # Monday the 21st has gone, so the next one is in the text's "next week".
    assert [(d["date"], d["council_text"]) for d in recycling["dates"]] == [("2026-12-28", "Crate")], recycling
    # Regression: once that next week began, the skill said nothing covered it.
    _, body = run_cli(Web(address, [SAMPLES["palmerston_north_row"]]), "next", "32 The Square", today=date(2026, 12, 28))
    recycling = body["results"][0]["collections"][1]
    assert recycling["this_week"]["status"] == "last_week" and "dates_note" not in recycling, recycling
    assert [(d["date"], d["council_text"]) for d in recycling["dates"]] == [("2026-12-28", "Crate")], recycling
    # Its Monday in that week has gone, or the text is two weeks old.
    for today in (date(2026, 12, 29), date(2027, 1, 4)):
        _, body = run_cli(Web(address, [SAMPLES["palmerston_north_row"]]), "next", "32 The Square", today=today)
        assert body["results"][0]["collections"][1]["dates"] == [], today
    week = body["results"][0]["collections"][1]["this_week"]
    assert week["status"] == "out_of_date" and week["council_text"] is None
    # Regression: text for a week that has ended still gave a recycling date.
    bag, recycling = body["results"][0]["collections"]
    assert bag["dates"] and recycling["regular_day"] == "Monday" and recycling["dates"] == [] and "out of date" in recycling["dates_note"], recycling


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
    code, body = run_cli(Web(address, page, "<p></p>", do_search=search, map=[("1 Example Street Marewa", "Lot 1 DP 1")]), "next", "1 Example Street")
    assert code == 0 and [(c["what"], c["regular_day"]) for c in body["results"][0]["collections"]] == [("Rubbish collection", "Every Monday - Out by 7am"), ("Recycling collection", "Every Friday - Out by 7am")]
    assert "0001" not in json.dumps(body)
    blank = {"success": True, "html": SAMPLES["napier_html"].replace("1 Example Street", "").replace("Every Monday - Out by 7am", "No Collection")}
    code, _ = run_cli(Web(address, blank, "<p></p>", do_search=search, map=[("1 Example Street Marewa", "Lot 1 DP 1")]), "next", "1 Example Street")
    assert code == 6


def bins(council: str, addresses: list[dict], rows: list[tuple], detail: str | None = None, on_map: tuple = ()) -> dict:
    """The result for address 1, given (council address, legal description) search rows and the collection reply's address."""
    search = [{"value": f"{text} (000{i}A)", "valuation_id": f"000{i}A", "sufi_id": "1", "ra_unique_id": "1", "legal_description": legal} for i, (text, legal) in enumerate(rows)]
    if council == NAPIER:  # Napier's search has no legal description
        search = [{k: v for k, v in row.items() if k != "legal_description"} for row in search]
    page = {"success": True, "html": SAMPLES["napier_html"].replace("1 Example Street", rows[0][0] if detail is None else detail)}
    # Address 1 is the one asked for; LINZ returns it by id, then every address on the same street and number.
    web = Web(addresses, page, "<p></p>", do_search=search, map=list(on_map))
    record = cli.address_record(addresses[0])
    with mock.patch.object(cli, "address_by_id", lambda _id: record):
        code, body = run_cli(web, "next", "--address-id", "1")
    assert code == 0, body
    return body["results"][0]


HASTINGS, NAPIER = "Hastings District", "Napier City"


def example(suburb: str, town: str, council: str = HASTINGS, address_id: int = 1, number: str = "1") -> dict:
    return linz(address_id, number, "Example Street", suburb, town, council)


def test_other_locality_name_needs_the_councils_map() -> None:
    """Regression: 236 Middle Road is in Pukahu for LINZ and Havelock North for the council."""
    address, row = [example("Pukahu", "Hastings")], ("1 Example Street HAVELOCK NORTH 4130", "LOT 2 DP 5  LOT 49 DP 7")
    record = bins(HASTINGS, address, [row], on_map=[("1 Example Street HAVELOCK NORTH 4130", "Lot 2 DP 5 Lot 49 DP 7")])
    assert len(record["collections"]) == 2 and any("property map" in w and "HAVELOCK NORTH" in w for w in record["warnings"]), record
    for on_map in (
        [],  # nothing mapped here
        [("3 Example Street HAVELOCK NORTH 4130", row[1])],  # another number
        [("1 Example Street HAVELOCK NORTH 4130", "LOT 3 DP 5")],  # another parcel with the same text
        [("1 Example Street HAVELOCK NORTH 4157", row[1])],  # another postcode
        [(None, None)],
    ):
        record = bins(HASTINGS, address, [row], on_map=on_map)
        assert record["status"] == "address_not_confirmed" and "collections" not in record, (on_map, record)
        assert row[0] in record["message"] and "000" not in record["message"], record


def test_a_shared_city_name_is_not_enough() -> None:
    """Regression: 51 Stock Road, Bridge Pa, Hastings was answered from the council's PAKI PAKI HASTINGS row."""
    here = example("Bridge Pa", "Hastings")
    for text in ("1 Example Street PAKI PAKI HASTINGS 4178", "1 Example Street Clive Hastings", "1 Example Street (Clive)", "1 Example Street (Clive) HASTINGS"):
        assert bins(HASTINGS, [here], [(text, "")])["status"] == "address_not_confirmed", text
    # "HASTINGS" fits two LINZ addresses, or sits beside a more exact row, so only the map can say which it is.
    twin, plain = example("Longlands", "Hastings", address_id=2), ("1 Example Street HASTINGS 4175", "LOT 1 DP 1")
    exact = ("1 Example Street PAKI PAKI HASTINGS 4178", "LOT 2 DP 2")
    for addresses, rows in (([here, twin], [plain]), ([here], [plain, exact]), ([here], [plain, ("1 Example Street HASTINGS 4120", "LOT 3 DP 3")])):
        assert bins(HASTINGS, addresses, rows)["status"] == "address_not_confirmed", rows
        record = bins(HASTINGS, addresses, rows, on_map=[plain])
        assert {c["council_address"] for c in record["collections"]} == {plain[0]} and len(record["collections"]) == 2, record
    # Otherwise a town, suburb or row for a different known address is fine.
    clive = example("Clive", "", address_id=2)
    for addresses, rows in (([here], [plain]), ([here], [("1 Example Street BRIDGE PA HASTINGS 4175", "LOT 1 DP 1")]), ([here, clive], [plain, ("1 Example Street CLIVE 4180", "")])):
        assert len(bins(HASTINGS, addresses, rows, on_map=[rows[0]])["collections"]) == 2, rows


def test_matching_text_is_checked_on_the_map_too() -> None:
    """Regression: when the text matched, the legal description was not compared, so another parcel's days were given."""
    here, row = [example("Bridge Pa", "Hastings")], ("1 Example Street BRIDGE PA HASTINGS 4175", "LOT 2 DP 2")
    for on_map in ([], [(row[0], "LOT 1 DP 1")], [(row[0], None)], [("3 Example Street BRIDGE PA HASTINGS 4175", row[1])]):
        assert bins(HASTINGS, here, [row], on_map=on_map)["status"] == "address_not_confirmed", on_map
    assert bins(HASTINGS, here, [(row[0], None)], on_map=[row])["status"] == "address_not_confirmed"
    # Flats share a parcel, and the map may show the other flat.
    flat = [example("Bridge Pa", "Hastings", number="3/1")]
    row = ("3/1 Example Street BRIDGE PA HASTINGS 4175", "LOT 2 DP 2")
    assert len(bins(HASTINGS, flat, [row], on_map=[("1/1 Example Street BRIDGE PA HASTINGS 4175", "Lot 2 DP 2")])["collections"]) == 2
    # Regression: a map showing only flat 2 confirmed the plain street number on the same parcel.
    row = ("1 Example Street BRIDGE PA HASTINGS 4175", "LOT 2 DP 2")
    refused = bins(HASTINGS, here, [row], on_map=[("2/1 Example Street BRIDGE PA HASTINGS 4175", "Lot 2 DP 2")])
    assert refused["status"] == "address_not_confirmed" and "map shows 2/1 Example Street" in refused["message"], refused
    # Regression: a search that found only a flat was "no collection listed".
    for council, who in ((HASTINGS, here), (NAPIER, [example("Marewa", "Napier", NAPIER)])):
        got = bins(council, who, [("2/1 Example Street", "LOT 2 DP 2")])
        assert got["status"] == "address_not_confirmed" and "2/1 Example Street" in got["message"], got
    # Napier gives no legal description, so its map must show this number and road in this suburb.
    marewa = [example("Marewa", "Napier", NAPIER)]
    for shown, fine in (("1 Example Street Marewa", True), ("1 Example Street", True), ("1 Example Street Taradale", False), ("2 Example Street Marewa", False), (None, False)):
        got = bins(NAPIER, marewa, [("1 Example Street", "")], on_map=[(shown, "Lot 1 DP 1")])
        assert ("collections" in got) == fine, (shown, got)
    # Regression: 3/1 was confirmed by a map that only showed 2/1.
    flat = [example("Marewa", "Napier", NAPIER, number="3/1")]
    for shown, fine in ((["2/1 Example Street Marewa"], False), (["3/1 Example Street Marewa"], True), (["2/1 Example Street Marewa", "3/1 Example Street Marewa"], True), (["1 Example Street Marewa"], True)):
        got = bins(NAPIER, flat, [("3/1 Example Street", "")], on_map=[(text, "Lot 1 DP 1") for text in shown])
        assert ("collections" in got) == fine, (shown, got)
    # Nor does a flat on the map confirm the plain street number.
    assert bins(NAPIER, marewa, [("1 Example Street", "")], on_map=[("2/1 Example Street Marewa", "Lot 1 DP 1")])["status"] == "address_not_confirmed"


def test_a_neighbours_record_is_not_this_address() -> None:
    """Regression: 1 The Octagon, Dunedin was answered with the 36 records of George Street properties on the same land."""
    def ask(number: str, *texts: str | None) -> dict:
        rows = [{"collectionDay": day, "fmtaddress": text, "pickWeek": "1", "CurrentWeek": "n"} for day, text in zip(("Monday", "Tuesday", "Friday"), texts)]
        code, body = run_cli(Web([example("Central", "Dunedin", "Dunedin City", number=number)], rows), "next", f"{number} Example Street, Dunedin")
        assert code == 0, body
        return body["results"][0]

    wrong = ask("1", "4 - 10 George Street Dunedin", "2A George Street Dunedin")
    assert wrong["status"] == "address_not_confirmed" and "collections" not in wrong and "2A George Street" in wrong["message"], wrong
    for number, texts, days in (
        ("1", ("1 Example Street Dunedin", "2A George Street Dunedin"), {"Monday"}),
        ("3/1", ("2 - 1 Example Street Dunedin", "3 - 1 Example Street Dunedin", "1 Example Street Dunedin"), {"Tuesday"}),
        ("3/1", ("2 - 1 Example Street Dunedin", "1 Example Street Dunedin"), {"Tuesday"}),
        ("1", ("1 Example Street Dunedin", "3 - 1 Example Street Dunedin"), {"Monday"}),
        ("1", (None,), set()),  # a day on a record with no address could be a neighbour's
    ):
        got = ask(number, *texts)
        assert {c["regular_day"] for c in got.get("collections", [])} == days, (number, texts, got)
    # Regression: the only record was for flat 2, and its Monday was given as the day for the whole of number 1.
    flats = ask("1", "2 - 1 Example Street Dunedin", "3 - 1 Example Street Dunedin")
    assert flats["status"] == "address_not_confirmed" and "2 - 1 Example Street Dunedin" in flats["message"], flats
    # Real council wording: several numbers in one record, a short "Nth", and a suburb that starts with a direction.
    west = {**cli.address_record(example("West Melton", "")), "number": "329", "road": "West Coast Road"}
    for text, fine in (("1/349 & 329 West Coast Road West Melton", True), ("329 West Coast Road West", False), ("349 West Coast Road West Melton", False), ("329 Old West Coast Road West Melton", False)):
        assert cli.names_this_address(west, text) == fine, text
    assert cli.names_this_address({**west, "road": "Gladstone Road North", "places": ["Mosgiel", None]}, "329 Gladstone Road Nth Mosgiel")
    for number, text in (("1", "1A Example Street Dunedin"), ("1", "1 Example Street North Dunedin"), ("3/1", "2 - 1 Example Street Dunedin"), ("1", "1 - 12 Example Street Dunedin")):
        assert ask(number, text)["status"] == "address_not_confirmed", (number, text)


def test_highway_abbreviations_are_the_official_road_name() -> None:
    """Regression: "1826 SH2" searched for roads starting with SH and found none."""
    for road in ("SH2", "SH 2", "sh-2", "State Hwy 2", "State Highway 2"):
        assert cli.split_address(f"1826 {road}, Napier") == ("1826", 1826, ["state", "hwy", "2", "napier"]), road
    assert cli.split_address("5 Shaw Road")[2] == ["shaw", "rd"]


def test_two_properties_with_the_same_council_text() -> None:
    """Live: two properties 60 km apart are both 1826 State Highway 2 HAWKES BAY."""
    rows = [("1 Example Street HAWKES BAY", "LOT 1 DP 1"), ("1 Example Street HAWKES BAY", "LOT 2 DP 2")]
    addresses = [example("Tangoio", "Napier"), example("Te Hauke", "Otane", address_id=2)]
    assert len(bins(HASTINGS, addresses, rows, on_map=[rows[1]])["collections"]) == 2
    blank = [(text, " ") for text, _legal in rows]
    # A missing legal description confirms nothing, even when only one row came back.
    for shown, on_map in ((rows, []), (blank, [rows[1]]), ([(rows[0][0], None)], [rows[1]]), ([(rows[0][0], None)], [(rows[0][0], None)])):
        assert bins(HASTINGS, addresses, shown, on_map=on_map)["status"] == "address_not_confirmed"


def test_collection_reply_must_be_about_the_same_address() -> None:
    """Regression: the reply could name another town, or 1577 Middle Road when 1627 was asked for."""
    for council, address, row, wrong in (
        (NAPIER, example("Marewa", "Napier", NAPIER), "1 Example Street", ["1 Example Street Taradale", "1 Example Street (Taradale)", "1 Example Street Taradale Napier"]),
        (HASTINGS, example("Mahora", "Hastings"), "1 Example Street HASTINGS 4120", ["1 Example Street Clive", "1 Example Street CLIVE HASTINGS 4120", "1 Example Street HASTINGS 4175"]),
    ):
        for detail in [*wrong, "3 Example Street", "1A Example Street", "1/1 Example Street", "1 Example Street North", "1 Other Street"]:
            record = bins(council, [address], [(row, "LOT 1 DP 1")], detail, [(row, "LOT 1 DP 1")])
            assert record["status"] == "address_not_confirmed" and "collections" not in record, (detail, record)
            assert f"collection answer was for {detail}" in record["message"], record
        for detail in (row, row.upper(), "1 Example Street"):
            assert len(bins(council, [address], [(row, "LOT 1 DP 1")], detail, [(row, "LOT 1 DP 1")])["collections"]) == 2, detail
    # A row matched on the map does not excuse a reply that names a third place.
    row = ("1 Example Street HAVELOCK NORTH 4130", "LOT 1 DP 1")
    assert bins(HASTINGS, [example("Pukahu", "Hastings")], [row], "1 Example Street CLIVE 4130", [row])["status"] == "address_not_confirmed"


def test_the_council_saying_no_is_not_a_collection() -> None:
    """Regression: "NO RUBBISH COLLECTION AVAILABLE." was given as a collection, with status ok."""
    address = [linz(1, "1", "Example Street", "Marewa", "Napier", "Napier City")]
    search = [{"value": "1 Example Street (0001)", "valuation_id": "1", "sufi_id": "1", "ra_unique_id": "1"}]
    rubbish, recycling = "Every Monday - Out by 7am", "Every Friday - Out by 7am"
    depot = "NO RECYCLING COLLECTION AVAILABLE. Your nearest Green Bin Recycling Location is Mona Road"

    def ask(first: str, second: str) -> dict:
        page = {"success": True, "html": SAMPLES["napier_html"].replace(rubbish, first).replace(recycling, second)}
        code, body = run_cli(Web(address, page, "<p></p>", do_search=search, map=[("1 Example Street Marewa", "Lot 1 DP 1")]), "next", "1 Example Street 4110")
        assert code == 0, body
        return body["results"][0]

    none = ask("NO RUBBISH COLLECTION AVAILABLE.", depot)
    assert none["status"] == "no_collection_listed" and "does not collect" in none["message"], none
    assert [(c["available"], c["regular_day"], c["dates"]) for c in none["collections"]] == [(False, None, [])] * 2
    assert none["collections"][1]["council_text"] == depot
    mixed = ask(rubbish, "NO KERBSIDE RECYCLING SERVICE.")
    assert mixed["status"] != "no_collection_listed" and mixed["collections"][0]["dates"] and mixed["collections"][1]["available"] is False, mixed
    assert any("postcode you gave (4110) was not checked" in w for w in mixed["warnings"]), mixed
    assert "available" not in ask("No collection on Christmas Day. Every Monday", recycling)["collections"][0]


def test_a_street_number_is_not_a_postcode() -> None:
    for text in ("Flat 2, 1000 Main Road", "2/1000 Main Road", "2 - 1000 Main Road", "1000 Main Road", ""):
        assert cli.postcode_note(text) == "", text
    for text in ("Flat 2, 1000 Main Road, Levin 5510", "1000 Main Road 5510 Levin"):
        assert "(5510)" in cli.postcode_note(text), text


def test_an_unchecked_postcode_is_always_mentioned() -> None:
    """Regression: ", New Zealand" after the postcode hid the warning, and lists of candidates never had it."""
    here, there = example("Marewa", "Napier", NAPIER), example("Taradale", "Napier", NAPIER, address_id=2)
    search = [{"value": "1 Example Street (0001)", "valuation_id": "1", "sufi_id": "1", "ra_unique_id": "1"}]
    web = Web([here], {"success": True, "html": SAMPLES["napier_html"]}, "<p></p>", do_search=search, map=[("1 Example Street Marewa", "Lot 1 DP 1")])
    for typed, said in (("1 Example Street, Napier 6011, New Zealand", True), ("1 Example Street, Napier 6011", True), ("1 Example Street, 6011 Napier", True), ("1 Example Street, Napier", False)):
        for command, linz_rows in (("next", [here]), ("next", [here, there]), ("lookup", [here, there])):
            web.addresses = linz_rows
            code, body = run_cli(web, command, typed)
            assert code == 0 and all(("(6011) was not checked" in json.dumps(r)) == said for r in body["results"]), (typed, command, body)
        # Also when no day is given: an unconfirmed address, another skill's council, or no source.
        for web_there in (Web([here], {"success": True}, do_search=search), Web([example("Epsom", "Auckland", "Auckland")]), Web([example("Kaikoura", "", "Kaikoura District")])):
            code, body = run_cli(web_there, "next", typed.replace("Napier", ""))
            assert code == 0 and "collections" not in body["results"][0] and ("was not checked" in body["results"][0]["message"]) == said, (typed, body)


def test_an_address_that_is_not_current_is_flagged() -> None:
    """Regression: an address_id for a proposed address was answered as if people lived there."""
    row = [{"Rubbish": "Friday", "WheelieBin": "1", "GlassCrate": "2"}]
    dunedin = [{"collectionDay": "Monday", "fmtaddress": "2 Other Street Dunedin", "pickWeek": "1", "CurrentWeek": "n"}]
    for council, answer, status in (("Masterton District", row, "holiday_not_checked"), ("Auckland", None, "other_skill"), ("Kaikoura District", None, "not_covered"), ("Dunedin City", dunedin, "address_not_confirmed")):
        for state, said in (("Proposed", True), (None, True), ("Current", False)):
            address = linz(1, "1", "Example Street", "Kelburn", "", council)
            address["attributes"]["address_lifecycle"] = state
            code, body = run_cli(Web([address], answer), "next", "--address-id", "1")
            record = body["results"][0]
            assert code == 0 and record["status"] == status, (council, record)
            assert ("may not be built or in use" in json.dumps(record)) == said, (council, state, record)


def test_western_bay_private_fields_stay_out() -> None:
    address = [linz(1, "1", "Example Street", "Waihi Beach", "Waihi Beach", "Western Bay of Plenty District")]
    pages = {"addressSearch2": SAMPLES["wbop_search_xml"], "addressInfo2": SAMPLES["wbop_info"]}
    flat = {**pages, "addressSearch2": pages["addressSearch2"].replace("<LocationText>1 ", "<LocationText>2/1 ")}
    assert flat != pages
    only = run_cli(Web(address, notice="<p></p>", **flat), "next", "1 Example Street")[1]["results"][0]
    assert only["status"] == "address_not_confirmed" and "2/1 EXAMPLE STREET" in only["message"], only
    code, body = run_cli(Web(address, notice="<p></p>", **pages), "next", "1 Example Street")
    text = json.dumps(body)
    assert code == 0 and body["results"][0]["collections"][0]["dates"][0]["date"] == "2026-12-25", body
    assert not any(word in text for word in ("Assisted", "Absentee", "LegalDesc", "RatingCategory", "00001*"))
    # The collection reply must be about the property asked for: its place, number and valuation reference.
    for old, new in (('"Lat":"-38.0"', '"Lat":"-37.0"'), ('"Address":"1 EXAMPLE STREET"', '"Address":"3 EXAMPLE STREET"'), ('"ValuationId":"00001*001*00*"', '"ValuationId":"00001*009*00*"')):
        assert old in SAMPLES["wbop_info"], old
        reply = SAMPLES["wbop_info"].replace(old, new)
        _, body = run_cli(Web(address, notice="<p></p>", addressSearch2=SAMPLES["wbop_search_xml"], addressInfo2=reply), "next", "1 Example Street")
        assert body["results"][0]["status"] == "address_not_confirmed" and "collections" not in body["results"][0], new

    # Live: a property with no bins has a message in place of the list. Any other missing list is a changed format.
    for message, expected in (("Valuation has no Active Service Connections", (0, "no_collection_listed")), ("Try again later", (6, None))):
        reply = json.dumps({"GetRefuseInformationByValuationResponse": {"GetRefuseInformationByValuationResult": {"ValuationFound": "true", "ServiceZone": "Urban", "Message": message}}})
        code, body = run_cli(Web(address, notice="<p></p>", addressSearch2=SAMPLES["wbop_search_xml"], addressInfo2=reply), "next", "1 Example Street")
        assert (code, body["results"][0]["status"] if code == 0 else None) == expected, body


def test_errors_never_repeat_the_address() -> None:
    secret = "https://api2.hcc.govt.nz/x?address_string=1+Secret+Street"
    for error, code in ((cli.nzfetch.FetchError(f"HTTP 500 from {secret}"), 5), (cli.nzfetch.Blocked(f"{secret} blocked"), 4), (cli.nzfetch.RateLimited(secret, retry_after="60"), 4), (cli.nzfetch.UnexpectedReply(f"invalid JSON from {secret}: x"), 6), (cli.nzfetch.UnexpectedReply(f"HTTP 404 from {secret}"), 6)):
        with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=error):
            try:
                cli.request(secret, "x")
            except cli.SourceError as exc:
                assert exc.code == code and "Secret" not in str(exc) + exc.url
            else:
                raise AssertionError("error swallowed")


def test_a_404_that_stops_partway_is_an_outage() -> None:
    """Regression: Hamilton answers "no schedule" with a 404, and a stall while reading it ended in a traceback."""
    class Stalls(io.BytesIO):
        def read(self, *_args):
            raise fault

    for fault in (TimeoutError("The read operation timed out"), ConnectionResetError(), http.client.IncompleteRead(b"")):
        failure = cli.nzfetch.UnexpectedReply("HTTP 404 from https://api2.hcc.govt.nz/x")
        failure.__cause__ = urllib.error.HTTPError("https://api2.hcc.govt.nz/x", 404, "Not Found", {}, Stalls())
        with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=failure):
            try:
                cli.request("https://api2.hcc.govt.nz/x", "x", missing_text="No schedule found for address")
            except cli.SourceError as exc:
                assert exc.code == 5 and "stopped answering" in str(exc), exc
            else:
                raise AssertionError("error swallowed")


def test_addresses_go_to_linz_in_the_request_body() -> None:
    web = Web([])
    run_cli(web, "next", "10 O'Neill Street; DROP")
    url, form = web.asked[0]
    assert "?" not in url and "10" in form["where"] and ";" not in form["where"]
    assert urllib.parse.urlsplit(url).query == ""


def test_a_fortnightly_bin_gets_no_date_unless_the_council_gives_one() -> None:
    address = [linz(1, "1", "Example Street", "Rolleston", "Rolleston", "Selwyn District")]
    row = {"COLLECTION_DAY": "Friday", "Address_full": "1 Example Street, Rolleston"}
    rows = [{**row, "ChargeType": "recycling", "COLLECTION_FREQUENCY": "Fortnightly", "COLLECTION_SCHEDULE": "2"},
            {**row, "ChargeType": "rubbish 80 litre", "COLLECTION_FREQUENCY": "Weekly", "COLLECTION_SCHEDULE": "2"}]
    for today, friday in ((date(2026, 12, 1), "2026-12-04"), (date(2026, 12, 8), "2026-12-11")):
        code, body = run_cli(Web(address, rows), "next", "1 Example Street, Rolleston", today=today)
        recycling, rubbish = body["results"][0]["collections"]
        assert code == 0 and recycling["dates"] == [] and recycling["regular_day"] == "Friday", recycling
        assert "fortnightly" in recycling["dates_note"], recycling
        assert [d["date"] for d in rubbish["dates"]] == [friday] and "dates_note" not in rubbish, rubbish
    out = io.StringIO()
    with mock.patch.object(cli, "request", Web(address, rows)), mock.patch.object(cli, "nz_today", lambda: date(2026, 12, 1)), contextlib.redirect_stdout(out):
        assert cli.main(["next", "1 Example Street, Rolleston"]) == 0
    assert "No date given: the council says fortnightly" in out.getvalue() and out.getvalue().count("2026-12-04") == 1, out.getvalue()


def test_a_week_group_alone_gives_no_date() -> None:
    """Live: Manchester Street, Feilding is only "U-Wednesday-2", and was given a date for the next Wednesday."""
    def ask(council: str, row: dict) -> dict:
        address = [linz(1, "1", "Example Street", "Exampleton", "Exampleton", council)]
        return run_cli(Web(address, [row], "<p></p>"), "next", "1 Example Street, Exampleton", today=date(2026, 8, 12))[1]["results"][0]

    road = {"Road_Label": "Example Street", "Locality": "Feilding"}
    for council, row, day in (
        ("Manawatu District", {**road, "Refuse_Day": "U-Wednesday-2"}, "U-Wednesday-2"),
        ("Gore District", {"Day": "Monday", "Council": "Gore", "Week": 1}, "Monday"),
        ("Waimakariri District", {"CollectionDay": "Monday", "LOCATION": "x", "AreaType": "y", "CollectionWeek": "Week 1"}, "Monday"),
        ("Lower Hutt City", {"Collection_Day": "Monday", "Day_Zone": "Monday Zone 2"}, "Monday"),
    ):
        record = ask(council, row)
        item = record["collections"][0]
        assert record["status"] == "ok" and item["regular_day"] == day and item["dates"] == [] and "week group" in item["dates_note"], record
    # Twice a week, with no group, is an ordinary schedule.
    item = ask("Manawatu District", {**road, "Refuse_Day": "U-Monday and Thursday"})["collections"][0]
    assert [d["weekday"] for d in item["dates"]] == ["Thursday", "Monday"] and "dates_note" not in item, item
    item = ask("Masterton District", {"Rubbish": "Friday", "WheelieBin": "1", "GlassCrate": "2"})["collections"][0]
    assert item["what"] == "Rubbish" and item["dates"][0]["date"] == "2026-08-14", item


def test_a_council_saying_no_recycling_is_not_a_recycling_day() -> None:
    address = [linz(1, "1", "Example Street", "Central", "Palmerston North", "Palmerston North City")]
    row = {"BAG_DAY": "Monday", "RECYCLE_DAY": "Monday", "DESCRIPTION": "x", "CollectionDate": 1797764400000, "CollDescr": "No Recycle collection"}

    def ask(**change: object) -> dict:
        bag, recycling = run_cli(Web(address, [{**row, **change}]), "next", "1 Example Street", today=date(2026, 12, 22))[1]["results"][0]["collections"]
        assert bag["dates"], bag
        return recycling

    # Regression: "No Recycle collection" is about one week, and was given as the council never collecting recycling here.
    item = ask()
    assert item["dates"] == [] and item["regular_day"] == "Monday" and "available" not in item and "No Recycle collection" in item["dates_note"], item
    # "Every week" goes on past the next week, until the text itself is out of date.
    for today, want in ((date(2026, 12, 29), ["2027-01-04"]), (date(2027, 1, 4), [])):
        always = {**row, "CollectionDate": 1797811200000, "CollDescr": "Bin and Crate every week"}
        item = run_cli(Web(address, [always]), "next", "1 Example Street", today=today)[1]["results"][0]["collections"][1]
        assert [d["date"] for d in item["dates"]] == want, (today, item)
    # A day field of "None" is the standing answer.
    item = ask(RECYCLE_DAY="None", DESCRIPTION="Collect Bag Every Week - No Recycling")
    assert item["dates"] == [] and item["regular_day"] is None and item["available"] is False and "No Recycling" in item["council_text"], item
    # One live area says both "None" and "Crate this week", so neither can be passed on as the answer.
    item = ask(RECYCLE_DAY="None", CollDescr="Crate this week / Bin Next week")
    assert item["dates"] == [] and item["regular_day"] is None and "available" not in item and "Check with the council" in item["dates_note"], item
    # Regression: the contradiction was headed "No Recycling", and once the week had passed it became a plain "not collected here".
    odd = {**row, "RECYCLE_DAY": "None", "DESCRIPTION": "Collect Bag Every Week - No Recycling", "CollDescr": "Crate this week / Bin Next week"}
    for today in (date(2026, 12, 22), date(2026, 12, 28), date(2027, 1, 20)):
        item = run_cli(Web(address, [odd]), "next", "1 Example Street", today=today)[1]["results"][0]["collections"][1]
        assert item["dates"] == [] and not {"available", "council_text"} & item.keys() and "contradicts itself" in item["dates_note"], item
    for text, day, want in (
        ("Bin this week / Crate Next week", "Monday", "Crate"), ("Bin this week / Crate Next week", "Friday", "Bin"),
        ("Crate this week / Bin Next week", "Friday", "Crate"), ("Bin and Crate every week", "Monday", "Bin and Crate"),
        ("Bin and Crate every week", "Friday", "Bin and Crate"), ("Bin this week", "Friday", "Bin"), ("Bin this week", "Monday", None), ("See website", "Friday", None),
    ):
        item = ask(CollDescr=text, RECYCLE_DAY=day)
        assert [d["council_text"] for d in item["dates"]] == ([want] if want else []) and ("dates_note" in item) == (want is None), (text, day, item)


def test_the_country_can_be_abbreviated_with_spaces() -> None:
    for text in ("9 Richmond Avenue, Taupo, N. Z.", "9 Richmond Avenue, Taupo, N Z 3330", "9 Richmond Avenue, Taupo, N.Z."):
        assert cli.split_address(text)[2] == cli.split_address("9 Richmond Avenue, Taupo, NZ")[2], text


def test_a_councils_spelling_of_a_flat_or_letter_is_found() -> None:
    # Regression: "2 - 1 Green Street", as Dunedin writes flat 2 at number 1, was refused as an address that doesn't exist.
    def found(text: str, *numbers: str) -> dict:
        web = Web([linz(n, number, "Green Street", "Mosgiel", "Mosgiel", "Dunedin City") for n, number in enumerate(numbers, 1)])
        return run_cli(web, "lookup", text)[1]

    for text in ("2 - 1 Green Street Mosgiel", "2-1 Green Street, Mosgiel", "2 \u2013 1 Green Street Mosgiel", "Unit 2 - 1 Green St", "2/1 Green Street"):
        rows = found(text, "2", "1", "2/1")["results"]
        assert [(r["status"], r["address_id"]) for r in rows] == [("match", 3)], text
    assert "read as 2/1" in found("2 - 1 Green Street", "2/1")["results"][0]["message"]
    assert "message" not in found("2/1 Green Street", "2/1")["results"][0]
    for text in ("15 - 30 A Green Street", "15 - 30 A, Green Street, Mosgiel", "15/30a Green Street"):
        assert [r["status"] for r in found(text, "15/30A")["results"]] == ["match"], text
    assert [r["status"] for r in found("30 A Green Street", "30A", "30")["results"]] == ["match"]
    # "12-16" can be a range or flat 12 at 16. When LINZ has both, both are listed and neither is looked up.
    for text in ("12-16 Green Street", "12 - 16 Green Street"):
        rows = found(text, "12-16", "12/16")["results"]
        assert [(r["status"], r["address_id"]) for r in rows] == [("ambiguous_address", 1), ("ambiguous_address", 2)], rows
        only = found(text, "12", "16", "12-16")["results"]
        assert [(r["status"], r["address_id"]) for r in only] == [("match", 3)] and "message" not in only[0], only
        flat = found(text, "12", "16", "12/16")["results"]  # regression: "2-38 Geddis Street" hid flat 2/38
        assert [(r["status"], r["address_id"]) for r in flat] == [("match", 3)] and "read as 12/16" in flat[0]["message"], flat
    # `next` says how it read the number.
    code, body = run_cli(Web([linz(1, "2/1", "Green Street", "Mosgiel", "Mosgiel", "Nowhere District")]), "next", "2 - 1 Green Street")
    assert code == 0 and "read as 2/1" in body["results"][0]["message"], body


def test_an_apostrophe_can_be_left_out() -> None:
    # Regression: "4 D Urville Place" was refused, and so was any road with the apostrophe after the second letter.
    for text, road in (("4 D Urville Place", "D'Urville Place"), ("4 DUrville Pl", "D'Urville Place"), ("4 D\u2019Urville Place", "D'Urville Place"),
                       ("4 O' Connell St", "O'Connell Street"), ("4 NorEast Drive", "Nor'East Drive"), ("4 Nor East Dr", "Nor'East Drive"), ("4 Nor' East Drive", "Nor'East Drive"), ("4 Bacons Lane", "Bacon's Lane"), ("4 A Street", "A Street")):
        web = Web([linz(1, "4", road, "Kelvin Grove", "Palmerston North", "Palmerston North City"), linz(2, "4", "Durham Street", "Kelvin Grove", "Palmerston North", "Palmerston North City")])
        rows = run_cli(web, "lookup", text + ", Palmerston North")[1]["results"]
        assert [(r["status"], r["address_id"]) for r in rows] == [("match", 1)], text
        starts = re.findall(r"LIKE '((?:[^']|'')*)%'", web.asked[0][1]["where"])
        assert any(road.upper().replace("'", "''").startswith(start) for start in starts), (text, starts)


def test_different_days_along_one_road_are_not_a_confirmed_day() -> None:
    """Live: Gladstone Road, Gisborne has Wednesday and Friday stretches within 100 m of number 811."""
    row = lambda day, area="A": {"TRASH_DAY": day, "ROADNAME": "EXAMPLE STREET", "CollectionArea": area, "Notes": ""}  # noqa: E731
    address = [linz(1, "1", "Example Street", "Whataupoko", "Gisborne", "Gisborne District")]
    ask = lambda rows: run_cli(Web(address, rows), "next", "1 Example Street")[1]["results"][0]  # noqa: E731
    for rows, listed in (([row("Wednesday"), row("Friday", "B")], "Friday; Wednesday"), ([row("Wednesday"), row(None)], "Wednesday; no day")):
        record = ask(rows)
        assert record["status"] == "address_not_confirmed" and "collections" not in record, record
        assert listed in record["message"] and "gdc.govt.nz" in record["message"], record
    record = ask([row("Wednesday"), row("Wednesday", "B")])
    assert [c["regular_day"] for c in record["collections"]] == ["Wednesday"] * 2 and any("same weekday" in w for w in record["warnings"]), record


def test_overlapping_areas_with_different_days_say_so() -> None:
    address = [linz(1, "1", "Example Street", "Kelburn", "Taupo", "Taupo District")]
    for days, warned in ((("Monday", "Tuesday"), True), (("Monday", "Monday"), False)):
        rows = [{"Collection_Day": day, "Location": str(i)} for i, day in enumerate(days)]
        record = run_cli(Web(address, rows, "<p></p>"), "next", "1 Example Street")[1]["results"][0]
        assert len(record["collections"]) == 2 and any("different days for the same bin" in w for w in record["warnings"]) is warned, record


def run() -> int:
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    return len(tests)


if __name__ == "__main__":
    print(f"[PASS] {run()} offline tests")
