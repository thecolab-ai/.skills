#!/usr/bin/env python3
"""Offline checks on a trimmed copy of the real page and workbook."""
import io
import zipfile
from datetime import date
from unittest import mock

import support
from harness import FIXTURES, check, offline, text

LIVE_PROBES = (
    (("charges",), 60),
    (("charges", "Ashburton"), 1),
)
FILE = "water-sector-Data-3-December-2026.xlsx"
PAGES = {"/initial-observations-on-pricing-in-the-water-sector/": (FIXTURES / "index.html").read_bytes(), FILE: (FIXTURES / "charges.xlsx").read_bytes()}


def edited(*changes: tuple[str, str]) -> dict:
    """The workbook with replacements in its text. Each must hit something."""
    out, hits = io.BytesIO(), {old: 0 for old, _ in changes}
    with zipfile.ZipFile(io.BytesIO(PAGES[FILE])) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            body = source.read(name).decode()
            for old, new in changes:
                hits[old] += body.count(old)
                body = body.replace(old, new)
            target.writestr(name, body)
    assert all(hits.values()), hits
    return {**PAGES, FILE: out.getvalue()}


def run() -> None:
    code, data = offline(edited(("Whanganui/Ruapehu CCO", "")), "charges", "Whanganui")
    check("missing suppliers cannot prove a joint estimate", code == 0 and not data["results"][0]["same_estimate_as"])
    code, data = offline(edited(("wastewater charge for 2026/2027", "wastewater charge for 2025/2026")), "charges")
    check("charge year cannot be inferred from supplier alone", code == 6)
    code, data = offline(edited(("Business model (2026/2027)", "Business model (2027/2028)")), "charges")
    check("conflicting years are refused", code == 6)
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def names(data: dict) -> list[str]:
    return [r["district"] for r in data["results"]]


def checks() -> None:
    code, data = offline(PAGES, "charges", "Ashburton", "Auckland", "Whanganui")
    figures = {r["district"]: (r["average_charge_nzd"], r["charge_percent_of_median_income"]) for r in data["results"]}
    check("published figures", code == 0 and figures == {"Ashburton District": (1556, 1.68), "Auckland City": (1523, 1.18), "Whanganui District": (1824, 2.08)}, data)
    check("provenance", data["meta"]["latest_data"] == "2026-12-03" and data["meta"]["charge_year"] == "2026/27" and data["meta"]["file_version"] == "2" and
          data["meta"]["complete"] and "water supply and wastewater" in data["meta"]["charge_definition"], data["meta"])
    check("shared estimates are named", data["results"][2]["same_estimate_as"] == ["Ruapehu District"] and data["results"][0]["same_estimate_as"] == [] and
          "one figure" in str(data["meta"]["warnings"]), data)
    check("supplier now and expected", data["results"][2]["supplier_now"] == "Whanganui District Council" and data["results"][2]["supplier_expected"] == "Whanganui/Ruapehu CCO", data)
    code, data = offline(PAGES, "charges", "Hutt")
    check("every district with the word", names(data) == ["Hutt City", "Upper Hutt City"], data)
    code, data = offline(PAGES, "charges", "Lower Hutt")
    check("the everyday name of Hutt City", names(data) == ["Hutt City"], data)
    code, data = offline(PAGES, "charges", "Wairoa District Council")
    check("council names work and cents are kept", data["results"][0]["average_charge_nzd"] == 2730.48, data)
    code, data = offline(PAGES, "charges", "--supplier", "hawkes bay")
    check("names match without apostrophes or macrons", code == 0 and names(data) == ["Central Hawke's Bay District", "Hastings District", "Napier City"], data)
    code, data = offline(PAGES, "charges", "--sort", "dearest", "--limit", "2")
    check("dearest first, and a cut list says so", names(data)[0] == "Wairoa District" and data["meta"]["total"] == 12 and not data["meta"]["complete"], data)
    code, data = offline(PAGES, "charges", "Auckland", "--class", "rural")
    check("no match is a true empty answer", code == 0 and data["results"] == [] and data["meta"]["complete"], data)
    code, data = offline(PAGES, "versions")
    check("versions, newest first", code == 0 and [v["version"] for v in data["results"]] == ["2", "1"] and "Watercare" in data["results"][0]["change"], data)

    for bad, words in ((("charges", "Raglan"), "council, not town"), (("charges", "Ashburton", "Atlantis"), "Atlantis"), (("charges", "--supplier", "Acme"), "Watercare"),
                       (("charges", "--class", "island"), "Metro; Provincial; Rural"), (("charges", ""), ""), (("charges", "--limit", "0"), "above 0")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)

    code, data = offline(edited(("<v>1556</v>", "<v>0</v>")), "charges")
    check("a zero charge is left out, named and marked partial", code == 0 and len(data["results"]) == 11 and data["meta"]["skipped_records"] == 1 and
          "Ashburton District" in str(data["meta"]["warnings"]) and not data["meta"]["complete"], data)
    code, data = offline(edited(("Average charge", "Median charge")), "charges")
    check("a renamed column is an error", code == 6 and "average_charge_nzd" in data["error"]["message"], data)
    code, data = offline(edited(("Annual estimated water supply and wastewater charge", "Annual estimated water, wastewater and stormwater charge")), "charges")
    check("a changed meaning is an error", code == 6 and "Sources" in data["error"]["message"], data)
    code, data = offline({**PAGES, FILE: PAGES[FILE][:3000]}, "charges")
    check("a cut-off workbook is an error", code == 6, data)
    code, data = offline({**PAGES, "/initial-observations-on-pricing-in-the-water-sector/": b"<p>water sector</p>"}, "charges")
    check("a page without the workbook is an error", code == 6 and "found 0" in data["error"]["message"], data)
    code, data = offline({**PAGES, FILE: support.SkillError(4, "network error: blocked")}, "charges")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked", data)
    with mock.patch.object(support, "today", lambda: date(2027, 7, 1)):
        code, data = offline(PAGES, "charges", "Ashburton")
    check("an ended year is flagged", "STALE" in str(data["meta"]["warnings"]), data["meta"])
    check("plain text", "Ashburton District | 1556 | 1.68" in text(PAGES, "charges"))


if __name__ == "__main__":
    run()
