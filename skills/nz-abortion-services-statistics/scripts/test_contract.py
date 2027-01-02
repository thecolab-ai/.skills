#!/usr/bin/env python3
"""Deterministic checks of the Word tables, suppressed cells, year choice and failures."""
import io
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from offline import ask, check_failures, saved  # noqa: E402

NEW = cli.BASE + "/publications/abortion-services-new-zealand-annual-report-2026"
OLD = cli.BASE + "/publications/abortion-services-aotearoa-new-zealand-annual-report-"
FILE = cli.BASE + "/system/files/2026-12/abortion-services-annual-report-2026-v4.docx"
FILE24 = cli.BASE + "/system/files/2024-12/Abortion-Services-Annual-Report-2024-v6.docx"


def docx(body: bytes) -> bytes:
    """The saved document text, put back in a Word file."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("word/document.xml", body)
    return out.getvalue()


BODY = saved("report-2026.xml")
SITE = {cli.SITEMAP: saved("sitemap.xml"), NEW: saved("page-2026.html"), FILE: docx(BODY),
        OLD + "2024": saved("page-2024.html"), FILE24: docx(saved("report-2024.xml"))}


def swap(old: str, new: str) -> dict:
    assert old.encode() in BODY, old
    return {**SITE, FILE: docx(BODY.replace(old.encode(), new.encode(), 1))}


def check_fixtures():
    data = ask(SITE, "national")
    assert data["results"] == [{"year": 2025, "area": "New Zealand", "surgical": 5731, "medical": 12239, "total": 17970, "suppressed": []}]
    meta = data["meta"]
    assert (meta["source_url"], meta["document_url"], meta["published"], meta["latest_data"]) == (NEW, FILE, "2026-12-10", "2025-12-31")
    assert "stale" not in meta and meta["table"].startswith("Table 2")
    old = ask(SITE, "national", "--year", "2023")
    assert old["results"][0]["total"] == 16277 and old["meta"]["source_url"] == OLD + "2024" and "stale" not in old["meta"]

    data = ask(SITE, "service")
    rows = {x["district_of_service"]: x["procedures"] for x in data["results"]}
    assert len(rows) == 17 and rows["Auckland"] == 4301 and rows["Waikato"] == 598 and rows["Hawke's Bay"] == 444
    assert data["meta"]["national_telehealth_not_in_districts"] == 5559
    west = ask(SITE, "service", "--district", "west coast", "--year", "2020")
    assert west["results"][0]["procedures"] is None and west["results"][0]["suppressed"] is True and not west["meta"]["partial"]
    assert west["meta"]["national_telehealth_not_in_districts"] is None and "had not started" in west["meta"]["note"]
    assert "fewer than 10 (suppressed)" in ask(SITE, "service", "--year", "2020", text=True)
    # A real district the table does not list is an empty answer that says so, and not a zero.
    none = ask(SITE, "service", "--district", "Hutt Valley")
    assert none["results"] == [] and "does not list Hutt Valley" in none["meta"]["note"]

    data = ask(SITE, "home")
    assert len(data["results"]) == 22 and data["results"][-1]["row"] == "total" and data["results"][-1]["early_medical"] == 11869
    waikato = ask(SITE, "home", "--district", "Waikato")["results"]
    assert waikato == [{"year": 2025, "district_of_domicile": "Waikato", "row": "district", "early_medical": 1122, "surgical": 524,
                        "medical_over_10_weeks": None, "suppressed": ["medical_over_10_weeks"]}]
    assert ask(SITE, "home", "--district", "tairawhiti", "--year", "2023")["results"][0]["medical_over_10_weeks"] == 0

    data = ask(SITE, "channels")
    assert [(x["year"], x["national_telehealth"], x["in_person"]) for x in data["results"]] == [
        (2022, 515, 4563), (2023, 3889, 3975), (2024, 5419, 4080), (2025, 5559, 4470)]
    assert ask(SITE, "channels", "--year", "2024")["results"][0]["national_telehealth_percent"] == 45.6

    for words in (("service", "--district", "Otago"), ("service", "--year", "2019"), ("home", "--year", "2022"), ("national", "--year", "2027"),
                  ("channels", "--year", "2021"), ("national", "--district", "Waikato"), ("service", "--year", "last"), ()):
        ask(SITE, *words, code=2)

    # One odd cell or row costs only itself.
    odd = ask(swap("4,301", "4,3O1"), "service")
    assert len(odd["results"]) == 16 and "Auckland" in odd["meta"]["skipped_records"][0]
    assert not ask(swap("4,301", "4,3O1"), "service", "--district", "Waikato")["meta"]["partial"]
    ask(swap("4,301", "4,3O1"), "service", "--district", "Auckland", code=6)
    odd = ask(swap(">Lakes<", ">Lake District<"), "home")
    assert len(odd["results"]) == 21 and odd["meta"]["skipped"] == 1
    odd = ask(swap("5,419", "n/a"), "channels")
    assert [x["year"] for x in odd["results"]] == [2022, 2023, 2025] and odd["meta"]["partial"]
    # A lost telehealth total is flagged, because the district rows leave those procedures out.
    lost = ask({**SITE, FILE: docx(BODY.replace(b"Number and percentage of total", b"Share of"))}, "service")
    assert lost["meta"]["national_telehealth_not_in_districts"] is None and lost["meta"]["partial"] and len(lost["results"]) == 17
    ask({**SITE, FILE: docx(BODY.replace("district of service".encode(), b"region"))}, "service", code=6)
    ask({**SITE, FILE: b"PK not a zip"}, "service", code=6)

    # The publication date is a detail. An odd or missing one does not lose the counts.
    for written in (b"10 Dec 2026", b"soon"):
        assert b"10 December 2026" in SITE[NEW]
        data = ask({**SITE, NEW: SITE[NEW].replace(b"10 December 2026", written)}, "national")
        assert data["results"][0]["total"] == 17970 and "published" not in data["meta"]
    # A newest report with only a PDF falls back to the one before, and says so.
    plain = {**SITE, NEW: SITE[NEW].replace(b".docx", b".pdf"), OLD + "2025": saved("page-2024.html").replace(b"Report 2024", b"Report 2025")
             .replace(b"17 December 2024", b"10 December 2025"),
             FILE24: docx(saved("report-2024.xml").replace(b"2023", b"2024"))}
    back = ask(plain, "national")
    assert back["results"][0]["year"] == 2024 and "2025" in back["meta"]["edition_warning"] and "no Word file" in back["meta"]["note"]
    ask(plain, "national", "--year", "2025", code=6)
    ask(plain, "service", "--year", "2025", code=6)
    ask({**SITE, NEW: saved("page-2024.html")}, "national", code=6)
    assert "STALE" in ask(SITE, "national", now=cli.r.datetime(2028, 3, 1, tzinfo=cli.r.nztime.NZ))["meta"]["note"]
    check_failures(SITE, cli.SITEMAP, "national")
    check_failures(SITE, NEW, "service")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("tables, suppressed cells, years, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
