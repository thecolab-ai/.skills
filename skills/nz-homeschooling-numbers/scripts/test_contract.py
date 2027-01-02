#!/usr/bin/env python3
"""Offline checks of the homeschooling counts against a trimmed copy of the real workbook."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
import figurenz_checks  # noqa: E402
import xlsx_fixture  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from figurenz_checks import Source, ask, listed, source_checks  # noqa: E402

SLUG = "0zV4Vmt8SrMesuhB"


def values(*args: str) -> list[tuple]:
    return [(r["year"], r["by"], r["label"], r["value"]) for r in ask("figures", *args)["results"]]


def changed(sheet: str, cells: dict, hidden: tuple = ()) -> Source:
    book = xlsx_fixture.load(figurenz_checks.FIXTURES / f"table-{SLUG}.json")
    book[sheet] = {k: v for k, v in {**book[sheet], **cells}.items() if v is not None}
    return Source({SLUG: xlsx_fixture.make(book, hidden)}, listed())


def check_fixture() -> None:
    reply = ask("figures")
    assert reply["results"] == [{"year": 2025, "period": "as at 1 July 2025", "by": "region", "label": "New Zealand",
                                 "value": 11010, "unit": "homeschooled students"}]
    assert reply["meta"]["latest_data"] == "2025-07-01" and reply["meta"]["released"] == "December 2025"
    assert "Te Kura" in reply["meta"]["provider_notes"]["exclusions"]

    # One name can be a district, a region or both. Each row says which.
    assert values("--area", "far north") == [(2025, "district", "Far North District", 373)]
    assert values("--area", "Whangarei", "--from", "2024") == [(2024, "district", "Whangārei District", 419), (2025, "district", "Whangārei District", 424)]
    assert values("--area", "Wellington") == [(2025, "region", "Wellington Region", 750), (2025, "district", "Wellington City", 106)]
    assert values("--area", "Wellington", "--by", "district") == [(2025, "district", "Wellington City", 106)]
    # The district sheet's "Auckland" is one old council out of seven. It must never pass for the whole city.
    auckland = ask("figures", "--area", "Auckland")
    assert [r["value"] for r in auckland["results"]] == [2278] and "merged in 2010" in auckland["meta"]["warnings"][0]
    assert "Auckland CBD" in ask("figures", "--area", "Auckland", "--by", "district", expected=2)["error"]["message"]
    assert values("--area", "Manukau") == [(2025, "district", "Auckland - Manukau District", 421)]
    hutt = ask("figures", "--area", "Hutt", expected=2)["error"]["message"]
    assert "Lower Hutt City; Upper Hutt City" in hutt
    assert "Far North District" in ask("figures", "--area", "Atlantis", expected=2)["error"]["message"]

    assert values("--by", "gender")[:2] == [(2025, "gender", "Male", 5583), (2025, "gender", "Female", 5426)]
    assert values("--by", "duration", "--label", "less than one year") == [(2025, "duration", "Less than one year", 2157)]
    assert values("--by", "age", "--label", "9") == [(2025, "age", "Age 09", 1023)]
    pacific = ask("figures", "--by", "ethnicity", "--label", "Pacific")["results"]
    assert len(pacific) == 7 and {r["group"] for r in pacific} == {"Pacific"} and pacific[2]["value"] == 65
    # A blank cell stays unknown.
    five, = ask("figures", "--by", "age", "--label", "5")["results"]
    assert five["value"] is None and five["not_published"] == "blank in the source"
    for wrong in (["--by", "age", "--area", "Tasman"], ["--label", "Male"], ["--by", "region", "--label", "x"], ["--by", "age", "--label", "40"]):
        ask("figures", *wrong, expected=2)

    # Unreadable cells: named when they are part of the answer, counted when they are not.
    odd = changed("Territorial Authority", {"AC4": "tbc"})
    reply = ask("figures", "--area", "Far North", source=odd)
    assert reply["meta"]["partial"] and "tbc" in reply["meta"]["skipped"][0] and not reply["results"]
    reply = ask("figures", "--area", "Whangārei", source=changed("Territorial Authority", {"AC4": "#N/A"}))
    assert not reply["meta"]["partial"] and reply["results"][0]["value"] == 424 and "1 rows elsewhere" in " ".join(reply["meta"]["warnings"])
    for sheet, cells in (("Duration", {"A1": "Something else"}), ("Student Age", {"AC3": "2030"}), ("Territorial Authority", {"A77": None, "A76": None, "A80": None, "A79": None, "A78": None})):
        ask("figures", source=changed(sheet, cells), expected=6)
    ask("figures", source=changed("Duration", {}, hidden=("Duration",)), expected=6)
    assert [r["option"] for r in ask("options")["results"]][:3] == ["--year", "--by region", "--by district"]
    assert "not published" not in ask("options", text=True)  # 2025 and "Age 05" are published
    source_checks(("figures", "--area", "Tasman", "--year", "2025"), SLUG)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
