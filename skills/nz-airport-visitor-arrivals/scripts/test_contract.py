#!/usr/bin/env python3
"""Deterministic contract test: discovery, port matching, symbols, odd rows and failures, all offline."""
import json
from functools import partial
from pathlib import Path

import cli
import skillbase
from smoke_test import fixture, replies
from testkit import ask, failures

from contract_test import audit_skill


def with_cells(**cells):
    def change(sheets):
        for name, values in cells.items():
            sheets[name.replace("_", " ")].update(values)
    return partial(replies, change=change)


def checks() -> None:
    fixture()
    everything = ask("visitors", replies=replies)["results"]
    assert [r["port"] for r in everything][-1] == "Rotorua airport" and len(everything) == 8
    rotorua = ask("visitors", "Rotorua Airport", replies=replies)
    assert rotorua["results"][0]["month"] is None and "not a zero" in rotorua["meta"]["notes"][-1]
    assert rotorua["results"][0]["year_ended"]["visitors"] == 0  # a published zero stays a zero
    assert rotorua["results"][0]["year_ended"]["change_percent"] is None
    aus = ask("visitors", "hamilton", "--from", "australia", replies=replies)["results"][0]
    assert aus["month"]["visitors"] == 1704 and aus["visitors_from"] == "Australia"
    assert len(ask("visitors", "AKL", "auckland", replies=replies)["results"]) == 1

    # Unknown names are errors that say what is published, never an empty answer or a zero.
    assert "Listed: Auckland airport" in ask("visitors", "Taupo", replies=replies, expect=2)["error"]["message"]
    assert "Published places: Australia" in ask("visitors", "--from", "Narnia", replies=replies, expect=2)["error"]["message"]
    for bad in ("2026-13", "October", "26-10", ""):
        ask("visitors", "--month", bad, expect=2)
    ask("visitors", "", expect=2)
    ask("visitors", "--month", "2026-12", replies=lambda url: skillbase.Fail(2, "no release"), expect=2)

    # A suppressed or inconsistent row is skipped and named. The others still answer.
    for cell in ("S", "", "999999"):
        data = ask("visitors", replies=with_cells(Table_5={"G41": cell}))
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Table 5: Hamilton airport (figures missing or inconsistent)"]
        assert next(r for r in data["results"] if r["port"] == "Hamilton airport")["month"] is None
    assert not ask("visitors", "--from", "Australia", replies=with_cells(Table_5={"G41": "S"}))["meta"]["partial"]
    assert ask("visitors", replies=with_cells(Table_8={"G7": "Total"}))["meta"]["partial"] is False
    ask("visitors", "--from", "Australia", replies=with_cells(Table_8={"G7": "x"}))
    for damage in ({"A4": "October 2026"}, {"A4": "Oktober month 2022–26"}, {"A3": "Moved"},
                   {"G41": "Infinity"}, {"G41": "1971.4"}, {"B41": ""}):
        part = ask("visitors", replies=with_cells(Table_5=damage))
        assert part["meta"]["partial"]
        assert not any("is published for Hamilton" in n for n in part["meta"]["notes"])
        if "B41" in damage:
            assert next(r for r in part["results"] if r["port"] == "Dunedin airport")["month"]["visitors"] == 548
    ask("visitors", "HLZ", replies=with_cells(Table_5={"G41": "S"}, Table_6={"G41": "S"}), expect=6)
    ask("visitors", "--from", "Australia", replies=with_cells(Table_7={"G7": "x"}, Table_8={"G7": "x"}), expect=6)
    # The wrong month, or no port table at all, is refused.
    ask("visitors", "--month", "2026-09", replies=replies, expect=6)
    ask("visitors", replies=with_cells(Table_5={"A35": "Port"}, Table_6={"A35": "Port"}), expect=6)
    ask("visitors", replies=lambda url: replies(url).replace(b"visitor-arrivals", b"travel"), expect=6)

    found = ask("releases", replies=replies)["results"]
    assert found[0]["month"] == "2026-10" and found[0]["released"] == "2026-12-10" and len(found) == 3
    failures("visitors")
    failures("releases")


def main() -> int:
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
