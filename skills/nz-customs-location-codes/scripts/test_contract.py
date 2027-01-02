#!/usr/bin/env python3
"""Offline checks of the workbook reader, the filters and the errors."""
import io
import json
import zipfile
from pathlib import Path

import cli
import customs
from contract_test import audit_skill
from fake_site import ask, check_failures, read

BOOK = customs.SITE + "/media/1qjcqoiu/location-of-goods.xlsx"
SITE = {cli.URL: read("page.html"), BOOK: read("location-of-goods.xlsx")}


def edited(part: str, old: str, new: str) -> dict:
    """The site with one change inside the workbook."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(SITE[BOOK])) as source, zipfile.ZipFile(out, "w") as copy:
        for name in source.namelist():
            text = source.read(name).decode()
            if name.endswith(part):
                assert old in text
                text = text.replace(old, new, 1)
            copy.writestr(name, text)
    return {**SITE, BOOK: out.getvalue()}


def check_fixtures() -> int:
    data = ask("find", "ports of auckland", "containers", site=SITE)
    row, = data["results"]
    assert (row["tf_or_port_authority_code"], row["cca_or_port_code"], row["notification"]) == ("40509799A", "NZAKL", "Messaging")
    assert data["meta"]["latest_data"] == "2026-12-17" and data["meta"]["source_url"] == BOOK
    assert data["meta"]["partial"] is False and data["meta"]["total"] == 1

    assert ask("find", "--code", "nzakl", site=SITE)["results"] == [row]
    shared = ask("find", "--code", "31773", site=SITE)
    assert shared["meta"]["total"] == 5 and "share this code" in shared["meta"]["notes"][0]
    capped = ask("find", "--code", "31773", "--limit", "2", site=SITE)
    assert capped["meta"]["truncated"] and capped["meta"]["total"] == 5 and len(capped["results"]) == 2
    # The same city is published in capitals and in mixed case.
    assert {r["city"] for r in ask("find", "--city", "gisborne", site=SITE)["results"]} == {"Gisborne", "GISBORNE"}
    unset = ask("find", "--notification", "not set up", site=SITE)["results"]
    assert unset and {r["notification"] for r in unset} == {"Not set up to receive TSW delivery notifications"}
    cities = {r["city"]: r["premises"] for r in ask("cities", site=SITE)["results"]}
    assert cities["Gisborne"] == 2

    # An apostrophe or full stops in the published name do not hide it, however the name is typed.
    named = edited("sharedStrings.xml", "<t>PORTS OF AUCKLAND – CONTAINERS</t>", "<t>NORMAN'S FREIGHT (N.Z.) LIMITED</t>")
    for text in ("normans freight nz", "norman's freight n.z.", "Norman’s"):
        assert ask("find", text, site=named)["meta"]["total"] == 1, text
    # No match is an answer about this edition of the list. A code is never matched in part.
    for args in (("--code", "3177"), ("--code", "ZZZZZ"), ("nonesuch",)):
        empty = ask("find", *args, site=SITE)
        assert empty["results"] == [] and empty["meta"]["total"] == 0 and "does not show" in empty["meta"]["notes"][-1]
    for args in ((), ("--city", "Atlantis"), ("--notification", "fax"), ("",), ("--code", " "), ("--limit", "0", "x"), ("--page", "2")):
        ask("find", *args, site=SITE, code=2)

    # One bad record is counted and named, and the good ones still come back.
    odd = ask("find", "--city", "Auckland", site=edited("sharedStrings.xml", "<t>31773</t>", "<t> </t>"))
    assert not odd["meta"]["partial"] and any(r["tf_or_port_authority_code"] is None for r in odd["results"])
    odd = ask("find", "--city", "Auckland", site=edited("sharedStrings.xml", "<t>PORTS OF AUCKLAND – CONTAINERS</t>", "<t></t>"))
    assert odd["meta"]["partial"] and odd["meta"]["skipped"] == 1 and "row " in odd["meta"]["notes"][0]
    # The workbook's own date is used, and a disagreement or an old edition is said.
    old = ask("cities", site=edited("sharedStrings.xml", "December 17, 2026", "January 5, 2024"))["meta"]
    assert old["latest_data"] == "2024-01-05" and "web page says" in old["notes"][0] and "days old" in old["notes"][1]

    ask("cities", site=edited("sharedStrings.xml", "TF Code/Port Authority Code", "Code"), code=6)
    ask("cities", site=edited("sharedStrings.xml", "as at December 17, 2026", ""), code=6)
    ask("cities", site={**SITE, cli.URL: SITE[cli.URL].replace(b".xlsx", b".csv")}, code=6)
    return check_failures("cities", site=SITE, url=cli.URL) + check_failures("cities", site=SITE, url=BOOK)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
