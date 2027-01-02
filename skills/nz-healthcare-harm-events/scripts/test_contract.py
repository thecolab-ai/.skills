#!/usr/bin/env python3
"""Deterministic checks of year choice, the Word tables, numbers the PDF disputes and failures."""
import io
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from offline import ask, check_failures, saved  # noqa: E402

LIBRARY = cli.BASE + "/resources/resource-library/"
PAGE = LIBRARY + "202425-health-and-disability-sector-harm-adverse-events/"
FILES = cli.BASE + "/assets/Our-work/System-safety/Adverse-events/Publications-resources/"
FILE = FILES + "202425-Health-and-disability-sector-harm-adverse-events-.docx"
BODY = saved("summary.xml").decode()


def docx(body: str) -> bytes:
    """The saved document text, put back in a Word file."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("word/document.xml", body.encode())
    return out.getvalue()


SITE = {cli.INDEX: saved("index.html"), PAGE: saved("page.html"), FILE: docx(BODY)}
OTHER_PDF = {**SITE, PAGE: SITE[PAGE].replace(cli.PDF["hash"].encode(), b"0" * 40)}


def swap(old: str, new: str, site=None) -> dict:
    assert old in BODY, old
    return {**(site or SITE), FILE: docx(BODY.replace(old, new, 1))}


def test_period_end():
    ask(swap("30 June 2025", "30 June 2026"), "services", code=6)


def test_short_ethnicity_row():
    cell = '<w:tc><w:p><w:r><w:t xml:space="preserve">3%</w:t></w:r></w:p></w:tc>'
    data = ask(swap(cell, ""), "ethnicity")
    assert data["meta"]["partial"] and {row["service"] for row in data["results"]} == {cli.HNZ}


def test_invalid_percentage():
    data = ask(swap(">90%<", ">990%<", OTHER_PDF), "ethnicity")
    assert data["meta"]["partial"] and all(row["percent_of_events"] <= 100 for row in data["results"])


def test_list_continues():
    page = SITE[cli.INDEX].replace(b"</body>", b'<a rel="next" href="?start=5">Next</a></body>')
    ask({**SITE, cli.INDEX: page}, "services", code=6)


def check_fixtures():
    test_period_end()
    test_short_ethnicity_row()
    test_invalid_percentage()
    test_list_continues()
    data = ask(SITE, "services")
    meta = data["meta"]
    assert [(x["service"], x["events"]) for x in data["results"]][:2] == [(cli.ARC, 2004), (cli.HNZ, 1071)] and len(data["results"]) == 9
    assert (meta["year"], meta["period_start"], meta["period_end"], meta["total_events"]) == ("2024/25", "2024-07-01", "2025-06-30", 3232)
    assert (meta["published"], meta["page_updated"], meta["source_url"]) == ("2026-06-30", "2026-08-03", PAGE)
    assert not meta["partial"] and all(x["agrees_with_pdf"] for x in data["results"]) and "1,392" in " ".join(meta["report_says"])
    falls = ask(SITE, "categories", "--category", "falls")
    assert [(x["service"], x["events"]) for x in falls["results"]] == [(cli.ARC, 1154), (cli.HNZ, 210)] and not falls["meta"]["partial"]
    assert ask(SITE, "categories", "--service", "rest home", "--category", "pressure injuries")["results"][0]["events"] == 748
    # The Word file says 235 medication events and the PDF says 27. Neither is given as the answer.
    odd = ask(SITE, "categories", "--service", "Health NZ", "--category", "medication")
    one = odd["results"][0]
    assert (one["events"], one["word_file_says"], one["pdf_says"], one["agrees_with_pdf"]) == (None, 235, 27, False)
    assert odd["meta"]["partial"] and "DISPUTED" in odd["meta"]["note"] and "add up to the stated totals" in odd["meta"]["note"]
    gone = ask(SITE, "categories", "--service", "Health NZ", "--category", "behaviour")["results"][0]
    assert gone["events"] is None and gone["word_file_says"] is None and gone["pdf_says"] == 235
    everything = ask(SITE, "categories")
    assert len(everything["results"]) == 22 and everything["meta"]["skipped"] == 8
    assert "Medication/IV fluids: DISPUTED (Word file says 235, PDF says 27)" in ask(SITE, "categories", text=True)
    ethnic = ask(SITE, "ethnicity", "--service", "hospitals")
    assert {x["ethnicity"]: x["percent_of_events"] for x in ethnic["results"]} == {"European": 67, "Māori": 17, "Pacific Peoples": 6, "Asian": 6, "Other": 3}
    for words in (("services", "--service", "dentist"), ("categories", "--category", "earthquake"), ("categories", "--service", "hospice"),
                  ("services", "--year", "2020"), ()):
        ask(SITE, *words, code=2)

    # With a new PDF the old comparison is dropped, and a table that does not add up is flagged.
    fresh = ask(OTHER_PDF, "categories", "--service", "aged care")
    assert not fresh["meta"]["compared_with_pdf"] and fresh["results"][0]["agrees_with_pdf"] is None and "were not compared" in fresh["meta"]["note"]
    assert fresh["meta"]["partial"] and "add to 1,998, not the stated 2,004" in fresh["meta"]["skipped_records"][0]
    assert not ask(OTHER_PDF, "services")["meta"]["partial"]

    # One odd cell costs only itself.
    data = ask(swap(">66<", ">sixty<"), "services")
    assert len(data["results"]) == 8 and "sixty" in data["meta"]["skipped_records"][0]
    assert not ask(swap(">66<", ">sixty<"), "services", "--service", "hospice")["meta"]["partial"]
    ask(swap(">66<", ">sixty<"), "services", "--service", "private", code=6)
    changed = ask(swap(">1,154<", ">1,254<"), "categories", "--category", "falls", "--service", "arc")
    assert changed["results"][0]["events"] is None and changed["results"][0]["word_file_says"] == 1254
    data = ask(swap(">90%<", ">most<"), "ethnicity")
    assert len(data["results"]) == 9 and data["meta"]["partial"]
    ask(swap("Health service", "Provider"), "services", code=6)
    ask(swap("1 July 2024", "the year"), "services", code=6)
    ask({**SITE, FILE: b"not a zip"}, "services", code=6)

    # A newer year with only a PDF falls back and says so. If neither year has a Word file, there is no answer.
    new = LIBRARY + "202526-health-and-disability-sector-harm-adverse-events/"
    later = {**SITE, cli.INDEX: SITE[cli.INDEX].replace(b"</body>", f'<a href="{new[len(cli.BASE):]}">2025/26</a></body>'.encode()),
             new: saved("page-2324.html").replace(b"2023/24", b"2025/26")}
    back = ask(later, "services")
    assert back["meta"]["year"] == "2024/25" and "2025/26" in back["meta"]["edition_warning"] and "2025/26" in back["meta"]["note"]
    old = LIBRARY + "202324-health-and-disability-sector-adverse-events/"
    ask({**SITE, PAGE: SITE[PAGE].replace(b".docx", b".txt"), old: saved("page-2324.html")}, "services", code=6)
    assert "STALE" in ask(SITE, "services", now=cli.r.datetime(2028, 6, 1, tzinfo=cli.r.nztime.NZ))["meta"]["note"]
    check_failures(SITE, cli.INDEX, "services")
    check_failures(SITE, PAGE, "categories")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("year choice, tables, disputed numbers, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
