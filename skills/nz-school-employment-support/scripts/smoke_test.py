#!/usr/bin/env python3
"""Offline checks on saved pages, then two live requests."""
from __future__ import annotations

from unittest.mock import patch

import cli
import runtime
from check_tools import FIXTURES, failures, invoke, live

STUDENTS, SCHOOLS, PROVIDERS = ((FIXTURES / f"{name}.html").read_text(encoding="utf-8")
                                for name in ("students", "schools", "providers"))


def ask(*args, **changed: str | None):
    pages = {cli.STUDENTS: STUDENTS, cli.SCHOOLS: SCHOOLS, cli.PROVIDERS: PROVIDERS}
    pages.update({getattr(cli, name): page for name, page in changed.items()})

    def reply(url, **_options):
        if pages[url] is None:
            raise runtime.nzfetch.FetchError("timed out")
        return pages[url].encode(), "text/html", url

    with patch.object(runtime.nzfetch, "fetch_bytes", side_effect=reply):
        return invoke(cli, *args)


def names(data: dict) -> list[str]:
    return [row["provider"] for row in data["results"]]


def check_school() -> None:
    code, data = ask("in-school")
    meta = data["meta"]
    assert code == 0 and len(data["results"]) == 14 and not meta["partial"] and meta["latest_data"] == "2026-07-09"
    assert {row["region"] for row in data["results"]} == {"Auckland", "Waikato", "Wellington", "Canterbury", "Otago - Southland"}
    assert data["results"][0]["areas_noted"] == ["South", "West"]
    assert "staff" not in str(data["results"]).lower() and "@" not in str(data["results"])

    # The two pages disagree on when the pilot ends: both dates are given.
    assert [row["ends"] for row in meta["pilot_dates"]] == ["2026-06-30", "2027-06-30"]
    assert any("different end dates" in note for note in meta["notes"]) and "parts of Auckland" in meta["coverage"]
    assert meta["programme_email"].endswith("@msd.govt.nz") and meta["referral_form"].endswith(".pdf")
    code, data = ask("in-school", SCHOOLS=None)
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 14
    assert any("has passed" in note for note in data["meta"]["notes"])

    assert names(ask("in-school", "--region", "canterbury")[1]) == ["Catapult Employment Services", "Choices New Zealand"]
    assert len(ask("in-school", "--region", "southland")[1]["results"]) == 3
    code, data = ask("in-school", "--region", "Nelson")
    assert code == 2 and "Waikato" in data["error"]["message"]

    sections = {row["section"]: row for row in ask("rules")[1]["results"]}
    assert "- a New Zealand citizen or a permanent resident." in sections["Who can take part"]["text"]
    assert "How to apply" in sections and not any("Staff Member" in str(row) for row in sections.values())


def check_wider_list() -> None:
    code, data = ask("employment-service", "--region", "northland")
    assert code == 0 and names(data)[:4] == ["APM Workcare", "Ember", "Explore Hāpainga Ora (Geneva Healthcare Ltd)",
                                            "Intent Employment – Northland"]
    assert {row["region"] for row in data["results"][4:]} == {"Nationwide"} and len(data["results"]) == 7
    first, second = data["results"][:2]
    assert first["emails"] == ["referrals@apmworkcare.co.nz"] and first["personal_emails_left_out"] == 1
    assert first["phone"].startswith("0800 236 756") and second["emails"] == [] and second["website"]
    everyone = ask("employment-service")[1]["results"]
    assert len(everyone) == 36 and "staff.member" not in str(everyone)
    assert next(r for r in everyone if r["provider"] == "Emerge Aotearoa Ltd")["phone"] is None
    assert names(ask("employment-service", "--search", "autism")[1]) == ["Autism New Zealand"]
    # Nothing found is an answer. An unknown region is not.
    code, data = ask("employment-service", "--search", "zebra")
    assert code == 0 and data["results"] == [] and not data["meta"]["partial"]
    assert ask("employment-service", "--region", "atlantis")[0] == 2

    # One provider without any detail is named, and the rest still answer.
    broken = PROVIDERS.replace("<h3>Ember</h3>", "<h3>Empty Trust</h3>\n<h3>Ember</h3>", 1)
    code, data = ask("employment-service", PROVIDERS=broken)
    assert code == 0 and data["meta"]["partial"] and "Empty Trust" in data["meta"]["skipped"][0]["record"]
    assert len(data["results"]) == 36
    assert ask("employment-service", PROVIDERS=PROVIDERS.replace("h3>", "h4>"))[0] == 6


def check_fixture() -> None:
    assert cli.role_email("employment.wellington@x.nz", "Autism New Zealand Wellington")
    assert not cli.role_email("jane.citizen@x.nz", "Citizen Trust Nelson") and not cli.role_email("jo@x.nz", "Jo Trust")
    check_school()
    check_wider_list()
    for bad in (["in-school", "--region", ""], ["employment-service", "--search", " "], ["providers"], []):
        assert ask(*bad)[0] == 2, bad
    for page in (STUDENTS.replace("Provider name", "Name"), STUDENTS.replace("Updated on", "On"), STUDENTS.replace("</html>", "")):
        assert ask("in-school", STUDENTS=page)[0] == 6
    failures(cli, "in-school")
    failures(cli, "employment-service")


def main() -> int:
    check_fixture()
    print("[PASS] fixture: both provider lists, pilot dates, rules, partial answers and failures")

    def school(data):
        assert data["meta"]["pilot_dates"] and not any("@" in str(row) for row in data["results"])

    ok = live(cli, "school providers", ["in-school"], school)
    ok &= live(cli, "Northland providers", ["employment-service", "--region", "Northland"],
               lambda data: [row for row in data["results"] if row["region"] == "Northland"][0]["website"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
