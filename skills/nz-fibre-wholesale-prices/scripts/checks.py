#!/usr/bin/env python3
"""Offline checks on trimmed copies of the real page and file."""
from datetime import date
from unittest import mock

import support
from harness import FIXTURES, check, offline, text, zipped

LIVE_PROBES = (
    (("prices", "--network", "Chorus"), 100),
    (("history", "--network", "Enable", "--product", "DFAS"), 5),
)
FILE = "Fibre_ID_Pricing_2026.07.1-csv.gz"
PAGES = {"/information-disclosed-by-fibre-providers/": (FIXTURES / "index.html").read_bytes(), FILE: zipped("prices.csv")}


def edited(*changes: tuple[str, str]) -> dict:
    return {**PAGES, FILE: zipped("prices.csv", *changes)}


def run() -> None:
    for date_text in ("2025-12-00", "2099-12-31"):
        code, data = offline(edited(("2025-12-31", date_text)), "prices", "--network", "Chorus")
        check("invalid month cannot be the newest price", code == 0 and data["meta"]["latest_data"] < "2025-12" and not data["meta"]["complete"])
    code, data = offline(edited(("56.28,$,", "56.28,cents,")), "prices", "--product", "Home Fibre 500")
    check("non-dollar prices are flagged", code == 0 and not data["meta"]["complete"] and all(r["monthly_charge"] is None for r in data["results"]))
    code, data = offline(edited(("$302.92", '"$3,02.92"')), "prices", "--product", "DFAS")
    check("bad thousands groups are not prices", code == 0 and all(r["monthly_charge"] != 302.92 for r in data["results"]))
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "prices", "--product", "home fibre 500")
    row = data["results"][0]
    check("published price, once for its four areas", code == 0 and len(data["results"]) == 1 and (row["month"], row["monthly_charge"], row["connection_charge"], len(row["areas"])) == ("2025-12", 56.28, 0, 4), data)
    check("provenance", data["meta"]["latest_data"] == "2025-12" and data["meta"]["file_release"] == "2026.07.1" and data["meta"]["complete"] and "warnings" not in data["meta"], data["meta"])
    code, data = offline(PAGES, "prices")
    rows = data["results"]
    check("each network's newest month", data["meta"]["newest_month_by_network"] == {"Chorus": "2025-12", "Enable Networks": "2025-06", "Northpower Fibre": "2025-03", "Tuatahi First Fibre": "2025-03"}, data["meta"])
    check("old networks are flagged, Chorus is not", "STALE" in str(data["meta"]["warnings"]) and "Chorus (" not in str(data["meta"]["warnings"]), data["meta"])
    check("a price written as text is read as dollars", next(r for r in rows if r["product"] == "DFAS")["monthly_charge"] == 302.92, rows)
    check("two prices for one name are both given", sorted(r["monthly_charge"] for r in rows if r["product"].startswith("HF2")) == [85.08, 90.75] and "more than one price for Enable Networks HF2" in str(data["meta"]["warnings"]), data)
    row = next(r for r in rows if r["product"] == "CO Co-locn Footprint (Full)")
    check("a name from the description, and words in place of a price", (row["monthly_charge"], row["connection_charge"], row["price_note"]) == (1825.68, None, "connection: Time & materials"), row)
    check("rounding noise is gone", next(r for r in rows if r["product"] == "Direct Fibre Access Service")["monthly_charge"] == 302.56, rows)

    code, data = offline(PAGES, "history", "--product", "hf2")
    check("history joins months at one price", [(r["from_month"], r["to_month"], r["monthly_charge"]) for r in data["results"]][-2:] == [("2025-06", "2025-06", 85.08), ("2025-06", "2025-06", 90.75)], data)
    code, data = offline(PAGES, "history", "--network", "Chorus", "--product", "fibre max")
    check("history shows the change", [(r["from_month"], r["to_month"], r["monthly_charge"]) for r in data["results"]] ==
          [("2022-01", "2022-01", 65), ("2023-09", "2023-09", 65), ("2023-10", "2023-10", 66.86), ("2024-02", "2024-02", 66.86)], data)
    code, data = offline(PAGES, "prices", "--product", "fibre max")
    check("a product no longer listed is an empty answer that says so", code == 0 and data["results"] == [] and "last listed 2024-02" in str(data["meta"]["warnings"]), data)
    code, data = offline(PAGES, "prices", "--month", "2025-12")
    check("a month only one network has is partial", {r["network"] for r in data["results"]} == {"Chorus"} and "PARTIAL: no price for 2025-12 from Enable" in str(data["meta"]["warnings"]) and not data["meta"]["complete"], data["meta"])
    code, data = offline(PAGES, "prices", "--month", "2024-01")
    check("a remark over two lines is one record", code == 0 and "skipped_records" not in data["meta"] and any("Appendix A: Charges CSA" in (r["price_note"] or "") for r in data["results"]), data)
    code, data = offline(PAGES, "prices", "--layer", "1", "--network", "uff")
    check("layer and old network name", [r["product"] for r in data["results"]] == ["Direct Fibre Access Service"], data)
    code, data = offline(PAGES, "prices", "--limit", "2")
    check("a cut list says so", data["meta"]["returned"] == 2 and data["meta"]["total"] == 10 and not data["meta"]["complete"], data["meta"])

    for bad, words in ((("prices", "--product", "gigatown"), "--network Chorus"), (("prices", "--product", "home fibre 900"), "Home Fibre 500"), (("prices", "--network", "Vector"), "Tuatahi"),
                       (("prices", "--month", "2021-06"), "2022-01 to 2025-12"), (("prices", "--month", "June"), "YYYY-MM"), (("history",), "--product"), (("prices", "--product", " "), "empty")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)

    line = next(x for x in (FIXTURES / "prices.csv").read_text(encoding="utf-8").splitlines() if "PQ|" in x and "Home Fibre 500,List prices|List Monthly charge" in x and "2025-12-31" in x)
    code, data = offline(edited((line, line.replace(",56.28,", ",dear,"))), "prices", "--product", "home fibre 500")
    check("one unreadable price is named and the rest returned", code == 0 and any(r["monthly_charge"] is None for r in data["results"]) and any(r["monthly_charge"] == 56.28 for r in data["results"]) and
          data["meta"]["skipped_records"] == 1 and not data["meta"]["complete"], data)
    code, data = offline(edited(("List prices|List Monthly charge", "List prices|Monthly")), "prices")
    check("a renamed measure is an error", code == 6 and "monthly_charge" in data["error"]["message"], data)
    code, data = offline(edited(("TEXT_INPUT", "REMARK")), "prices")
    check("a renamed column is an error", code == 6 and "TEXT_INPUT" in data["error"]["message"], data)
    code, data = offline({**PAGES, FILE: PAGES[FILE][:-40]}, "prices")
    check("a cut-off file is an error", code == 6 and "gzipped" in data["error"]["message"], data)
    code, data = offline({**PAGES, FILE: support.SkillError(4, "network error: blocked")}, "prices")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked", data)
    check("plain text", "Chorus | 2025-12 | Home Fibre 500 | 56.28 | 0 | - |" in text(PAGES, "prices", "--product", "home fibre 500"))


if __name__ == "__main__":
    run()
