#!/usr/bin/env python3
"""Offline checks of nz-local-election-statistics: the workbooks of 2013, 2019 and 2025 with all mayors and a few other rows."""
import io
import json
import zipfile
from unittest.mock import patch

import cli
import common
from contract_test import audit_skill
from harness import FIXTURES, SKILL, ask, bad, check_outages, fixture, good

FOLDER = "https://www.mcert.govt.nz/assets/Uploads/Local-government-documents/Local-elections-and-voting/Local-election-statistics/"
BOOKS = {2025: FOLDER + "2025/Local-Authority-Election-Statistics-2025.xlsx", 2019: FOLDER + "2019/2019-local-authority-elections-results.xlsx",
         2013: FOLDER + "2013/2013-Local-Authority-Election-Statistics.xlsx"}
PAGES = {year: cli.HOME + cli.EDITIONS[year][1] for year in cli.EDITIONS}


def edited(data: bytes, old: str, new: str) -> bytes:
    """A workbook with one text changed in its workbook list or shared texts."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        changed = 0
        for item in source.infolist():
            text = source.read(item.filename)
            if item.filename in ("xl/sharedStrings.xml", "xl/workbook.xml"):
                changed += text.count(old.encode())
                text = text.replace(old.encode(), new.encode())
            target.writestr(item, text)
    assert changed, old
    return out.getvalue()


def check_fixtures() -> None:
    saved = {year: {PAGES[year]: fixture(f"page-{year}.html"), BOOKS[year]: (FIXTURES / f"{year}.xlsx").read_bytes()} for year in BOOKS}
    new, middle, old = saved[2025], saved[2019], saved[2013]

    hamilton = good(["council", "Hamilton"], new)
    assert [item["contest"] for item in hamilton["results"]] == ["mayor", "council total"] and hamilton["meta"]["latest_data"] == "2025-10-11"
    mayor = hamilton["results"][0]
    assert (mayor["voters"], mayor["electors_in_contested_areas"], mayor["turnout_percent"], mayor["candidates"]) == (38063, 115433, 33.0, 12)
    assert mayor["sitting_mayor"] is None and mayor["voting_system"] == "STV" and mayor["source_problem"] is None
    assert "Department of Internal Affairs" in hamilton["meta"]["publisher"]
    series = good(["council", "hamilton city", "--type", "mayor", "--year", "2025,2019,2013"], {**new, **middle, **old})
    assert [(item["year"], item["voters"], item["turnout_percent"]) for item in series["results"]] \
        == [(2025, 38063, 33.0), (2019, 40497, 39.4), (2013, 37276, 38.3)]
    assert [item["sitting_mayor"] for item in series["results"]] == [None, "Defeated", "Re-elected"] and len(series["meta"]["other_source_urls"]) == 2

    wards = good(["place", "albert", "eden"], new)["results"]
    assert [(item["contest"], item["place"], item["subdivision"]) for item in wards] == [
        ("council ward", "Albert-Eden-Puket\u0101papa", None), ("local board", "Albert-Eden", "Maungawhau"), ("local board", "Albert-Eden", "Owairaka")]
    assert good(["place", "maori", "--type", "ward"], new)["results"]  # macrons need not be typed
    assert good(["place", "nowhere"], new)["results"] == []
    bay = good(["council", "Bay of Plenty", "--type", "ward"], new)["results"]
    assert bay and {item["contest"] for item in bay} == {"regional constituency"}

    # A missing count does not prove that the mayor was elected unopposed.
    header = {"overall turnout %": 0, "total voters": 1}
    missing = cli.record(2025, cli.MAYOR, "Hamilton", header, ["0.35", ""])
    assert missing["contested"] is True and missing["turnout_percent"] == 35 and missing["voters"] is None
    assert cli.record(2025, cli.MAYOR, "Hamilton", header, ["", ""])["contested"] is None
    assert cli.record(2025, cli.TOTAL, "Hamilton", header, ["0.35", "NaN"])["voters"] is None
    for value in ("5.172", "-0.2"):
        impossible = cli.record(2025, cli.TOTAL, "Hamilton", header, [value, ""])
        assert impossible["turnout_percent"] is None and impossible["source_problem"]
    assert good(["council", "Hurunui"], new)["results"][0]["contested"] is False

    # An uncontested election has no turnout. It is not a turnout of zero.
    quiet = [item for item in good(["council", "Otorohanga", "--type", "board"], new)["results"] if item["contested"] is False]
    assert quiet and all(item["voters"] is None and item["turnout_percent"] is None and item["candidates"] for item in quiet)
    code, text = ask(["council", "Otorohanga", "--type", "board"], new, text=True)
    assert code == 0 and "No vote was held here" in text

    # Tauranga did not vote in 2025, and the publisher says why.
    tauranga = good(["council", "Tauranga"], new)
    assert tauranga["results"] == [] and "2024" in tauranga["meta"]["not_in_data"][0]["reason"]

    # Inject a doubled summary row into an otherwise normal 2019 workbook.
    book = cli.workbook.read(middle[BOOKS[2019]], tuple(cli.EDITIONS[2019][2]))
    _, columns = cli.header_of(book["TA Summary"], "TA Summary")
    example = [""] * (max(columns.values()) + 1)
    for name, value in {
        "authority": "Tauranga City Council", "electoral system": "STV",
        "positions": "10", "candidates": "20", "contested wards": "3",
        "electors - total": "189690", "total electors (contested wards only)": "189690",
        "total voters": "78240", "overall turnout %": "0.412",
    }.items():
        example[columns[name]] = value
    book["TA Summary"].append(example)
    with patch.object(cli.workbook, "read", return_value=book):
        mayor, total = good(["council", "Tauranga", "--year", "2019"], middle)["results"]
    assert mayor["voters"] == 39120 and mayor["electors_in_contested_areas"] == 94845
    assert all(total[field] is None for field in cli.VOTE_FIGURES), total
    assert "mayoral" in total["source_problem"] and total["candidates"] == 20
    assert hamilton["results"][1]["voters"] and hamilton["results"][1]["source_problem"] is None

    # Mistakes in the files: misspelt councils are understood, impossible figures are not passed on.
    assert good(["council", "South Wairarapa", "--type", "mayor", "--year", "2019"], middle)["results"][0]["voters"]
    assert good(["council", "Palmerston North", "--type", "mayor"], new)["results"]
    whole = {item["contest"]: item for item in good(["national", "--year", "2019"], middle)["results"]}
    region = whole["regional council total"]
    assert region["turnout_percent"] is None and "517.2%" in region["source_problem"] and region["voters"] == 810062
    assert "does not fit" in whole["community board"]["source_problem"]
    kaikoura = {item["contest"]: item for item in good(["council", "Kaikoura", "--year", "2013", "--type", "ward"], old)["results"]
                + good(["council", "Kaikoura", "--year", "2013"], old)["results"]}
    assert kaikoura["council ward"]["voters"] is None and "do not fit" in kaikoura["council ward"]["source_problem"]
    assert kaikoura["council total"]["voters"] == 1600 and kaikoura["council total"]["areas_contested"] == 1
    assert good(["council", "Wairoa", "--year", "2013", "--type", "ward"], old)["results"][0]["voters"] == 3246  # a sound at-large row stays
    assert good(["council", "Whanganui", "--year", "2013", "--type", "mayor"], old)["results"][0]["council"] == "Whanganui District Council"

    totals = good(["national"], new)["results"]
    assert [(item["contest"], item["turnout_percent"]) for item in totals][:2] == [("mayor", 39.5), ("council total", 39.6)] and len(totals) == 5

    fewer = good(["national"], {**new, BOOKS[2025]: edited(new[BOOKS[2025]], "Total</t>", "Changed</t>")})
    assert fewer["meta"]["partial"] and len(fewer["results"]) == 4
    bad(["national"], {**new, BOOKS[2025]: edited(edited(new[BOOKS[2025]], "TOTAL</t>", "ALL</t>"), "Total</t>", "Changed</t>")}, 6)

    # An odd row is named. One lost election leaves the others. A lost sheet is an error.
    odd = {**new, BOOKS[2025]: edited(new[BOOKS[2025]], "Ashburton District Council", "Atlantis Council")}
    partial = good(["council", "Hamilton"], odd)["meta"]
    assert partial["partial"] and partial["skipped_count"] == 1 and "Atlantis" in partial["skipped"][0]["text"]
    lost = good(["council", "Hamilton", "--year", "2025,2019"], {**new, PAGES[2019]: common.nzfetch.FetchError("timed out")})
    assert lost["meta"]["partial"] and lost["meta"]["elections_lost"] == 1 and lost["meta"]["years_read"] == [2025]
    for before, after in (('name="Mayor"', 'name="Mayors"'), ("Overall turnout", "Turnout")):
        bad(["council", "Hamilton"], {**new, BOOKS[2025]: edited(new[BOOKS[2025]], before, after)}, 6)
    bad(["council", "Hamilton"], {**new, BOOKS[2025]: b"<html>moved</html>"}, 6)
    bad(["council", "Hamilton"], {PAGES[2025]: new[PAGES[2025]].replace(".xlsx", ".ods")}, 6, "workbooks")

    assert len(good(["councils"], {})["results"]) == 78
    bad(["council", "Wellington"], {}, 2, "Wellington City Council", "Wellington Regional Council")
    bad(["national", "--year", "2013"], {}, 7, "2019")
    for args in (["council", "Atlantis"], ["council", "council"], ["council", "Hamilton", "--year", "2020"], ["council", "Hamilton", "--type", "trust"],
                 ["council", "Hamilton", "--year", ""], ["place"], ["national", "--year", "soon"]):
        bad(args, {}, 2)
    check_outages(["council", "Hamilton"], PAGES[2025])
    check_outages(["national"], PAGES[2025])


if __name__ == "__main__":
    check_fixtures()
    audit = audit_skill(SKILL)
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    raise SystemExit(0 if audit["ok"] else 1)
