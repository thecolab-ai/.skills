#!/usr/bin/env python3
"""Offline behaviour tests for nz-camping-dog-rules, using trimmed copies of real map rows."""
from __future__ import annotations

import contextlib
import io
import json
from datetime import datetime
from pathlib import Path
from unittest import mock

import cli
from sources import BOUNDARIES, CAMPING, DOC, DOGS

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
ROWS = json.loads((FIXTURES / "map-rows.json").read_text(encoding="utf-8"))
HERE = ("--lat", "-43.628", "--lon", "172.727")


class Web:
    """Serves map rows by layer. `near` rows appear only when a distance is asked for."""

    def __init__(self, councils: list[str], rows: dict[str, object] | None = None, near: dict[str, list[dict]] | None = None, coast: list[str] | None = None, info: dict | None = None):
        self.councils, self.rows, self.near, self.coast = councils, rows or {}, near or {}, coast or []
        self.info = {"editingInfo": {"dataLastEditDate": 1796500000000}} if info is None else info

    def __call__(self, url: str, publisher: str, form: dict) -> dict:
        layer = url.removesuffix("/query")
        if layer == BOUNDARIES:
            names = self.councils + (self.coast if "distance" in form else [])
            return {"features": [{"attributes": {"TALB2026_V1_00_NAME": n}} for n in names]}
        answer = self.rows.get(layer, [])
        if isinstance(answer, Exception):
            raise answer
        if not url.endswith("/query"):
            return self.info
        if isinstance(answer, dict):
            return answer
        found = list(answer) + (self.near.get(layer, []) if "distance" in form else [])
        return {"features": [{"attributes": row} for row in found]}


def run_cli(web: Web, *argv: str) -> tuple[int, dict]:
    out = io.StringIO()
    with mock.patch.object(cli, "request", web), mock.patch.object(cli, "nz_now", lambda: datetime(2026, 12, 22)), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue())


def test_within_also_asks_the_council_across_the_boundary() -> None:
    """Regression: areas 2 km away were left out without a word when they were in the next council's area."""
    web = Web(["Christchurch City"], {CHCH_DOGS: []}, near={DOGS["Waimakariri District"]["url"]: []}, coast=["Waimakariri District", "Example District"])
    assert [r["council"] for r in run_cli(web, "dogs", *HERE)[1]["results"]] == ["Christchurch City"]
    code, body = run_cli(web, "dogs", *HERE, "--within", "2000")
    assert (code, [(r["council"], r["status"]) for r in body["results"]]) == (0, [
        ("Christchurch City", "no_area_at_point"), ("Example District", "no_map_found"), ("Waimakariri District", "no_area_at_point")])
    assert "point_note" not in body["results"][0] and "within 2000 metres" in body["results"][2]["point_note"]


CHCH_CAMP, CHCH_DOGS = CAMPING["Christchurch City"]["url"], DOGS["Christchurch City"]["url"]


def test_camping_returns_council_words_link_and_dates() -> None:
    code, body = run_cli(Web(["Christchurch City"], {CHCH_CAMP: [ROWS["christchurch_camping"]]}), "camping", *HERE)
    council, doc = body["results"]
    assert code == 0 and council["status"] == "areas_found" and doc["status"] == "no_area_at_point"
    area = council["areas"][0]
    assert area["rule"] == "Two nights in certified self-contained vehicles only"
    assert area["details"]["rule text"].startswith("Only certified self-contained vehicles are permitted")
    assert area["dates"]["last edited"] == "2024-07-09"
    assert council["bylaw"]["url"].startswith("https://ccc.govt.nz/") and council["source_url"] == CHCH_CAMP


def test_nothing_ever_grants_permission() -> None:
    webs = [
        Web(["Taupo District"], {CAMPING["Taupo District"]["url"]: [ROWS["taupo_open"]]}),
        Web(["Wellington City"]), Web([]), Web(["Christchurch City"]),
    ]
    for web in webs:
        for record in run_cli(web, "camping", *HERE)[1]["results"]:
            message = record["message"].lower()
            assert "you can" not in message and "allowed" not in message
            assert "not permission" in message or "rules may still apply" in message or "unknown" in message


def test_uncovered_council_and_open_sea_say_no_map_found() -> None:
    for councils in (["Wellington City"], [], ["Area Outside Territorial Authority"], ["Whakatane District"]):
        code, body = run_cli(Web(councils), "camping", *HERE)
        record = body["results"][0]
        assert code == 0 and record["status"] == "no_map_found" and record["message"].startswith("No map found"), councils
        assert body["results"][1]["publisher"] == "Department of Conservation"
    assert len(run_cli(Web(["Wellington City"]), "dogs", *HERE)[1]["results"]) == 1
    body = run_cli(Web(["Waitematā Local Board Area", "Ōrākei Local Board Area"]), "dogs", *HERE)[1]
    assert [r["council"] for r in body["results"]] == ["Auckland"]


def test_beach_below_the_tide_line_uses_nearby_council() -> None:
    web = Web(["Area Outside Territorial Authority"], {CHCH_DOGS: [ROWS["christchurch_dogs_2025"]]}, coast=["Christchurch City"])
    record = run_cli(web, "dogs", *HERE)[1]["results"][0]
    assert record["council"] == "Christchurch City" and record["status"] == "areas_found" and "2 km" in record["point_note"]


def test_replaced_proposed_and_repealed_dog_rules() -> None:
    new, old = ROWS["christchurch_dogs_2025"], ROWS["christchurch_dogs_2016"]
    web = Web(["Christchurch City"], {CHCH_DOGS: [new, old, {**new, "ServiceStatus": "Proposed"}, {**new, "SiteName": "Repealed", "RepealDate": 1761849775000}]})
    record = run_cli(web, "dogs", *HERE)[1]["results"][0]
    assert len(record["areas"]) == 2
    assert [a.get("cites_replaced_bylaw", False) for a in record["areas"]] == [False, True]
    text = " ".join(record["warnings"])
    assert "2 mapped area(s) here were left out" in text and "Bylaw 2025" in text


def test_nearby_areas_are_labelled() -> None:
    web = Web(["Christchurch City"], {CHCH_CAMP: []}, {CHCH_CAMP: [ROWS["christchurch_camping"]]})
    record = run_cli(web, "camping", *HERE, "--within", "300")[1]["results"][0]
    assert record["status"] == "no_area_at_point" and record["areas"][0]["match"] == "nearby" and record["areas"][0]["within_metres"] == 300
    web = Web(["Christchurch City"], {CHCH_CAMP: [ROWS["christchurch_camping"]]})
    assert [a["match"] for a in run_cli(web, "camping", *HERE, "--within", "300")[1]["results"][0]["areas"]] == ["at_point"]


def test_missing_rule_and_schedule_words() -> None:
    url = CAMPING["Taupo District"]["url"]
    record = run_cli(Web(["Taupo District"], {url: [{**ROWS["taupo_open"], "Status": None}]}), "camping", *HERE)[1]["results"][0]
    assert record["areas"][0]["rule"] is None and "no rule" in record["areas"][0]["rule_note"]
    dogs = DOGS["Taupo District"]["url"]
    row = ROWS["taupo_dogs"]
    record = run_cli(Web(["Taupo District"], {dogs: [row, {**row, "Schedule": "2c"}, {**row, "Schedule": "9z"}]}), "dogs", *HERE)[1]["results"][0]
    assert [a["rule"] for a in record["areas"]] == ["Areas where dogs are prohibited (First schedule)", "Dog exercise areas (Second schedule)", None]


def test_waitaki_drops_rows_without_a_status() -> None:
    url, row = CAMPING["Waitaki District"]["url"], ROWS["waitaki_camping"]
    web = Web(["Waitaki District"], {url: [row, {**row, "Status": None, "Notes": "staff note"}]})
    record = run_cli(web, "camping", *HERE)[1]["results"][0]
    assert len(record["areas"]) == 1 and "staff note" not in json.dumps(record)


def test_old_map_is_flagged() -> None:
    web = Web(["Gisborne District"], {}, info={"editingInfo": {"dataLastEditDate": 1569000000000}})
    assert any("2019-09" in w for w in run_cli(web, "dogs", *HERE)[1]["results"][0]["warnings"])
    web = Web(["Gisborne District"], {}, info={})
    record = run_cli(web, "dogs", *HERE)[1]["results"][0]
    assert record["data_date"] is None and any("does not publish an edit date" in w for w in record["warnings"])


def test_failures_are_not_empty_answers() -> None:
    down = cli.SourceError(5, "down", url=CHCH_CAMP, publisher="x")
    code, body = run_cli(Web(["Christchurch City"], {CHCH_CAMP: down}), "camping", *HERE)
    assert code == 0 and body["results"][0]["status"] == "source_failed" and "unknown" in body["results"][0]["message"]
    code, body = run_cli(Web(["Christchurch City"], {CHCH_CAMP: down, DOC["url"]: down}), "camping", *HERE)
    assert code == 5 and body["results"] == []
    for answer in ({"features": [{"attributes": {"Other": 1}}]}, {"features": [], "exceededTransferLimit": True}, {"rows": []}):
        code, body = run_cli(Web(["Christchurch City"], {CHCH_DOGS: answer}), "dogs", *HERE)
        assert code == 6 and body["error"]["type"] == "schema_failure", answer


def test_bad_points() -> None:
    for argv in (("--lat", "172.7", "--lon", "-43.6"), ("--lat", "nan", "--lon", "172"), ("--lat", "-33.8", "--lon", "151.2"), (*HERE, "--within", "9000"), (*HERE, "--within", "-5"), ("--lat", "-43")):
        code, body = run_cli(Web([]), "dogs", *argv)
        assert code == 2 and body["results"] == [], argv


def test_editor_names_are_never_requested() -> None:
    for cfg in [DOC, *CAMPING.values(), *DOGS.values()]:
        fields = [f.lower() for f in cli.source_fields(cfg)]
        assert not any(word in f for f in fields for word in ("editor", "creator", "user", "created_by", "phone")), cfg["url"]


def run() -> int:
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    return len(tests)


if __name__ == "__main__":
    print(f"[PASS] {run()} offline tests")
