#!/usr/bin/env python3
"""Offline checks of fee tables, clinic hours, enrolment wording, gaps and failures."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402

FEES = {cli.FEES: saved("fees.json")}
CLINICS = {cli.CLINICS: saved("clinics.json"), cli.ENROL: saved("enrolments.json")}
AFTER = {cli.AFTER: saved("after-hours.json")}


def changed(replies, url, *pairs):
    text = replies[url]
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new, 1)
    return {**replies, url: text}


def clinic(data, name):
    return next(r for r in data["results"] if name in r["clinic"])


def check():
    data = ask(FEES, "fees")
    assert len(data["meta"]["tables"]) == 4 and not data["meta"]["partial"] and data["meta"]["latest_data"] == "2026-07-07"
    gp = ask(FEES, "fees", "--table", "enrolled gp")["results"]
    assert gp[0]["age"] == "25+" and [c["amount_nzd"] for c in gp[0]["prices"]] == [65.0, 40.0, 20.0, 20.0]
    assert gp[3]["prices"][0] == {"column": "Doctor consult", "printed": "Free", "amount_nzd": 0.0}
    assert "B12 injection: $20" in [r.get("text") for r in gp]
    grouped = changed(FEES, cli.FEES, ("Enrolled Patients - GP Appointments", "Enrolled Patients (GP Appointments)"))
    assert len(ask(grouped, "fees", "--table", "GP")["results"]) == len(gp)
    assert len(ask(grouped, "fees", "--table", "(GP Appointments)")["results"]) == len(gp)
    casual = ask(FEES, "fees", "--table", "Casual")["results"]
    assert [c["amount_nzd"] for c in casual[0]["prices"]] == [115.0, 90.0, 65.0]
    assert casual[-1]["prices"][1] == {"column": "With CS card", "printed": "N/A", "amount_nzd": None}
    assert "18+: No CS card $115" in ask(FEES, "fees", text=True)
    ask(FEES, "fees", "--table", "dental", code=2)
    ask(FEES, "fees", "--table", " ", code=2)

    # Odd cells and rows: wording is kept, a damaged row or table is named, the rest is still given.
    worded = ask(changed(FEES, cli.FEES, ('"$65"', '"from $65"')), "fees")["results"][0]["prices"][0]
    assert worded == {"column": "Doctor consult", "printed": "from $65", "amount_nzd": None}
    gone = ask(changed(FEES, cli.FEES, ('"25+"', '""')), "fees")
    assert gone["meta"]["partial"] and "row 1" in gone["meta"]["skipped"][0] and len(gone["results"]) > 10
    untitled = ask(changed(FEES, cli.FEES, ('"col_1": "Age"', '"col_1": ""')), "fees")
    assert untitled["meta"]["skipped_count"] == 1 and len(untitled["meta"]["tables"]) == 3
    # A table that is there but unreadable is an error, not an unknown table.
    ask(changed(FEES, cli.FEES, ('"col_1": "Age"', '"col_1": ""')), "fees", "--table", "enrolled GP", code=6)
    ask(changed(FEES, cli.FEES, ('"fees"', '"prices"')), "fees", code=6)
    ask({cli.FEES: saved("fees.json").replace("$", "")}, "fees", code=6)
    ask(changed(FEES, cli.FEES, ('"publish"', '"draft"')), "fees", code=6)

    data = ask(CLINICS, "clinics")
    assert len(data["results"]) == 5 and data["meta"]["latest_data"] == "2026-08-05"
    assert clinic(data, "Merrilands")["new_patients"] == clinic(data, "Bell Block")["new_patients"] == "welcome"
    assert clinic(data, "Westown")["new_patients"] == "not stated" and not clinic(data, "Westown")["remarks"]
    moturoa = clinic(data, "Moturoa")
    assert "no hours for Sunday" in moturoa["remarks"][0] and "Saturday more than once" in moturoa["remarks"][1]
    assert clinic(data, "Urgent Care")["remarks"] == ["the clinic page gives no hours for Saturday or Sunday"]
    assert clinic(data, "Bell Block")["page_changed"] == "2026-03-23"
    assert "Check:" in ask(CLINICS, "clinics", "--clinic", "moturoa", text=True)
    ask(CLINICS, "clinics", "--clinic", "Waitara", code=2)

    # Other wording is passed on for people to read. It is never turned into a yes or no.
    said = "We are currently welcoming new patients at our Merrilands and Bell Block clinics."
    for wording, bell, moturoa in (
            ("Our Bell Block clinic is not accepting new patients.", "read enrolment_statement", "not stated"),
            ("We are welcoming new patients at all our clinics.", "welcome", "welcome"),
            ("We welcome you.", "not stated", "not stated")):
        now = ask(changed(CLINICS, cli.ENROL, (said, wording)), "clinics")
        assert clinic(now, "Bell Block")["new_patients"] == bell and clinic(now, "Moturoa")["new_patients"] == moturoa, wording
    assert "says nothing about new patients" in str(now["meta"]["notes"])

    broken = json.loads(saved("clinics.json"))
    broken[0]["acf"]["address"] = ""
    some = ask({**CLINICS, cli.CLINICS: json.dumps(broken)}, "clinics")
    assert some["meta"]["partial"] and "urgent-care" in some["meta"]["skipped"][0] and len(some["results"]) == 4
    ask({**CLINICS, cli.CLINICS: json.dumps(broken)}, "clinics", "--clinic", "Urgent Care", code=6)
    ask({**CLINICS, cli.CLINICS: "[]"}, "clinics", code=6)
    assert cli.day_list("Saturday & Sunday") == [5, 6] and cli.day_list("Mon – Fri") == [0, 1, 2, 3, 4]
    assert cli.day_list("Public holidays") is None

    after = ask(AFTER, "after-hours")
    assert any("0800 7722 7587" in r["text"] for r in after["results"]) and "111" in after["results"][-1]["text"]
    ask({cli.AFTER: saved("after-hours.json").replace("0800", "")}, "after-hours", code=6)
    network_errors(FEES, "fees")
    network_errors(CLINICS, "clinics")
    network_errors(AFTER, "after-hours")


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
