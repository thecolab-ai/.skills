#!/usr/bin/env python3
"""Deterministic contract test: units, nulls, series names, release discovery and failures, all offline."""
import json
from datetime import datetime
from functools import partial
from pathlib import Path
from unittest.mock import patch

import cli
import skillbase
from smoke_test import fixture, replies
from testkit import ask, failures

from contract_test import audit_skill


def one(*arguments: str, **options) -> dict:
    (row,) = ask(*arguments, replies=options.get("replies", replies))["results"]
    return row


def checks() -> None:
    fixture()
    # Every account keeps its own scale and meaning.
    assert one("tax", "total environmental taxes")["values"][0]["value"] == 5988
    assert one("tax", "base", "transport")["unit"] == "$ million"
    assert one("tax", "GST")["series"].startswith("All taxes:")
    assert one("energy", "hydro", "closing")["unit"] == "$ thousand"
    assert one("energy", "hydro", "generation", "share")["unit"] == "%"
    assert "does not state the unit" in one("energy", "price")["unit"]
    jobs = ask("marine", "total marine economy", "jobs", replies=replies)["results"]
    assert jobs[0]["values"][0]["value"] == 37923 and jobs[0]["unit"] == "people"
    assert one("energy", "hydro", "other changes")["values"][0]["value"] == -1230751

    # A blank stays null with a note. A published zero stays zero.
    blank = ask("marine", "marine services", "gdp", "--year", "2008", replies=replies)
    assert all(r["values"][0]["value"] is None for r in blank["results"]) and "not zero" in " ".join(blank["meta"]["notes"])
    zero = ask("tax", "local government", replies=replies)
    assert zero["results"][0]["values"][0]["value"] == 0 and "rounded" in zero["meta"]["notes"][-1]
    span = one("tax", "agriculture", "--from", "2023")["values"]
    assert [v["year_ended_march"] for v in span] == [2023, 2024] and span[0]["flag"] == "revised" and span[1]["flag"] is None

    assert "Published here: " in ask("energy", "nuclear", replies=replies, expect=2)["error"]["message"]
    ask("tax", "agriculture", "hydro", replies=replies, expect=2)
    for option in ("--year", "--from"):
        ask("tax", option, "0", expect=2)
    ask("tax", "--year", "1980", replies=replies, expect=2)
    ask("tax", "--year", "2024", "--from", "2023", expect=2)
    ask("tax", "--year", "latest", expect=2)
    ask("tax", "", expect=2)
    ask("water", expect=2)

    # An odd row is counted and named. A repeated year is not guessed at. Missing columns stop the answer.
    for new in ("2024,,,Transport,,Dollars,,Environmental Accounts,3015,", "2024,,,Transport,,Dollars,Millions,Environmental Accounts,3015,,P",
                "2024,,,Transport,,Dollars,Millions,Environmental Accounts,abc,", "x,,,Transport,,Dollars,Millions,Environmental Accounts,3015,",
                "2024,,,Transport,,Dollars,Millions,Environmental Accounts,3015,\n2024,,,Transport,,Dollars,Millions,Environmental Accounts,3016,"):
        data = ask("tax", replies=partial(replies, old="2024,,,Transport,,Dollars,Millions,Environmental Accounts,3015,", new=new))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1 and "Transport" in data["meta"]["skipped"][0]
        if "\n" in new:
            transport = next(r for r in data["results"] if r["series"].endswith("base: Transport"))
            assert transport["values"][0]["value"] is None
            assert "publishes none" not in str(data["meta"]["notes"])
    ask("tax", replies=lambda url: replies(url).replace(b"2024,", b"2022,"), expect=6)
    ask("tax", replies=partial(replies, old="data_value", new="value"), expect=6)
    ask("tax", replies=lambda url: replies(url).replace(b"environmental-tax-account", b"tax-account"), expect=6)

    # In March two years on, the newer release is tried first. If it is not out, the older one says so.
    def early(url):
        return skillbase.Fail(2, "not published") if "data-to-2025" in url else replies(url)
    with patch.object(cli.nztime, "now", lambda: datetime(2027, 3, 1)):
        ask("tax", replies=replies, expect=6)
        data = ask("tax", replies=early)
        assert "data to 2025 was not found" in data["meta"]["notes"][0]
        ask("tax", replies=lambda url: skillbase.Fail(2, "not published"), expect=6)
    failures("tax")


def main() -> int:
    report = audit_skill(Path(__file__).resolve().parents[1])
    with patch.object(cli.nztime, "now", lambda: datetime(2026, 12, 30)):
        checks()
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
