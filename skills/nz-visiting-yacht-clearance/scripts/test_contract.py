#!/usr/bin/env python3
"""Offline checks of the port lists, dated notices, stages and errors."""
import json
from pathlib import Path

import cli
import customs
from contract_test import audit_skill
from fake_site import ask, check_failures, read

SITE = {cli.URL: read("page.html"), customs.SITEMAP: read("sitemap.xml")}


def edited(old: str, new: str) -> dict:
    page = SITE[cli.URL].decode()
    assert old in page, old
    return {**SITE, cli.URL: page.replace(old, new).encode()}


def check_fixtures() -> int:
    def ports(*args, kind="port", site=SITE):
        return [row for row in ask("ports", *args, site=site)["results"] if row["kind"] == kind]
    arrival, departure = ports("arrival"), ports("departure")
    assert len(arrival) == 6 and len(departure) == 7 and len(ports()) == 13
    westhaven, = [row for row in arrival if "Westhaven" in row["text"]]
    assert "20 metres in length with a maximum beam of 5 metres] - booking required" in westhaven["text"]
    assert westhaven["listed_under"].startswith("The ports and marinas approved to receive")
    # Nelson is on the departure list only. Its arrival notice is given whichever direction is asked for.
    assert not any("Nelson" in row["text"] for row in arrival) and any("Nelson" in row["text"] for row in departure)
    nelson = ask("ports", "departure", "--place", "nelson", site=SITE)["results"]
    assert [(r["kind"], r.get("notice_date"), r["published_under"]) for r in nelson] == [
        ("notice", "2026-08-18", "Ports of arrival"), ("port", None, "Ports of departure")]
    assert [r["notice_date"] for r in ports(kind="notice")] == ["2026-08-18", "2026-08-18", "2026-04-15"]
    tauranga = ask("ports", "--place", "Tauranga", site=SITE)
    # The text after a notice that names the place comes with it.
    assert [r["kind"] for r in tauranga["results"]] == ["notice", "notice", "guidance"]
    assert "seeking to depart from Tauranga" in tauranga["results"][2]["text"]
    assert "not on Customs' arrival list" in tauranga["meta"]["notes"][0] and "not on Customs' departure list" in tauranga["meta"]["notes"][1]
    assert ports("--place", "whangarei") == ports("--place", "Whangārei") != []
    absent = ask("ports", "--place", "Gisborne", site=SITE)
    # A place that is not listed comes with the published rule that only approved ports may be used.
    assert absent["results"] == [] and "must be a port or marina that has been approved" in absent["meta"]["notes"][0]
    assert "You must depart New Zealand from a port that is a designated" in absent["meta"]["notes"][1]
    half = ask("ports", "--place", "nelson", site=SITE)["meta"]["notes"]
    assert "not on Customs' arrival list" in half[0] and not any("departure list" in note for note in half)
    # A notice written without "Update", or as a list line, still reaches someone asking about that place.
    reworded = ports("arrival", "--place", "nelson", kind="guidance", site=edited("Update 18 August 2026:&nbsp;</strong>Nelson", "From today </strong>Nelson"))
    assert "temporarily unavailable" in reworded[0]["text"]
    listed = ports("arrival", kind="notice", site=edited("<li>Opua Marine Park, Opua</li>", "<li>Update 1 December 2026: Opua is closed</li>"))
    assert listed[0]["notice_date"] == "2026-12-01"

    # A notice with a date that cannot be read is still shown, and no notices at all is a normal page.
    undated = ask("ports", site=edited("Update 18 August 2026:&nbsp;</strong>Nelson", "Update today: </strong>Nelson"))
    assert [r["notice_date"] for r in undated["results"] if r["kind"] == "notice"][0] is None
    assert "no readable date" in undated["meta"]["notes"][0]
    assert ports(kind="notice", site=edited("Update", "Earlier")) == []

    changes = ask("steps", "changes", site=SITE)
    text = {row["heading"]: row["text"] for row in changes["results"]}
    assert "replaced from 1 May 2027" in text["Removal of the C4G entry"]
    assert "From 1 September 2026" in text["Change in TIE conditions"]
    before = ask("steps", "before", site=SITE)["results"]
    assert any("at least 48 hours before you enter" in row["text"] for row in before)
    assert any(row["under"] == ["Evidence of value"] and row["heading"] == "Depreciation" for row in before)
    stages = {stage: len(ask("steps", stage, site=SITE)["results"]) for stage in cli.STAGES}
    assert min(stages.values()) >= 2, stages
    assert any("at least four hours before you leave" in r["text"] for r in ask("steps", "departure", site=SITE)["results"])
    # The two "Border processing levies" parts belong to different stages.
    assert all(r["stage"] == cli.STAGES["arrival"] for r in ask("steps", "arrival", site=SITE)["results"])

    meta = changes["meta"]
    assert meta["latest_data"] == "2026-12-15" and meta["sitemap_modified"] == "2026-12-14T20:11:59Z"
    alone = ask("ports", site={**SITE, customs.SITEMAP: customs.nzfetch.Blocked("challenge")})
    assert alone["meta"]["latest_data"] == "2025-08-07" and "could not be read" in alone["meta"]["notes"][-1]
    for args in (("ports", "sideways"), ("ports", "--place", ""), ("steps",), ("steps", "tax"), ("harbours",)):
        ask(*args, site=SITE, code=2)
    ask("ports", site=edited(">Ports of arrival<", ">Ports<"), code=6)
    ask("steps", "changes", site=edited("Changes to small craft processes", "Changes"), code=6)
    return check_failures("ports", site=SITE, url=cli.URL) + check_failures("steps", "arrival", site=SITE, url=cli.URL)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
