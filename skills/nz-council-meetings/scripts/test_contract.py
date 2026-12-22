#!/usr/bin/env python3
"""Deterministic contract, parser and failure tests. No network."""
import contextlib
import io
import json
import sys
from datetime import datetime
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))

import nzfetch  # noqa: E402
from contract_test import audit_skill  # noqa: E402

import cli  # noqa: E402
import infocouncil as ic  # noqa: E402

FIXTURES = SKILL / "tests" / "fixtures"
TABLE = (FIXTURES / "table-listing.html").read_text(encoding="utf-8")
SLASH = (FIXTURES / "table-slash-dates.html").read_text(encoding="utf-8")
CARDS = (FIXTURES / "cards-listing.html").read_text(encoding="utf-8")
AGENDA = (FIXTURES / "agenda-index.html").read_text(encoding="utf-8")
BASE = "https://huttcity.infocouncil.biz/"
NOW = datetime(2026, 12, 22, 15, 0, tzinfo=ic.NZ)


def show_year(page: str, year: int) -> str:
    """The same page with another year selected."""
    page = page.replace('<option selected="selected" value="2026">', '<option value="2026">')
    page = page.replace('<option selected="selected" value="2024">', '<option value="2024">')
    assert f'<option value="{year}">' in page
    return page.replace(f'<option value="{year}">', f'<option selected="selected" value="{year}">')


def no_rows(page: str) -> str:
    return page[: page.index("<tbody>")] + "<tbody></tbody></table></div></form></body></html>"


def run(*argv: str, pages=None, now: datetime = NOW):
    """Run the CLI with fetches answered by pages(url, form)."""
    calls = []

    def fetch(url, **options):
        calls.append((url, options.get("data")))
        answer = pages(url, (options.get("data") or b"").decode())
        if isinstance(answer, Exception):
            raise answer
        body, final = answer if isinstance(answer, tuple) else (answer, url)
        return body.encode(), "text/html", final

    out = io.StringIO()
    with mock.patch.object(nzfetch, "fetch_bytes", fetch), mock.patch.object(cli, "now_nz", lambda: now), \
            mock.patch.object(cli, "PAUSE_SECONDS", 0), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue()), calls


def raises_layout(call) -> None:
    try:
        call()
    except ic.LayoutError:
        return
    raise AssertionError("a changed layout was accepted")


def test_table_layout() -> None:
    listing = ic.parse_listing(TABLE, BASE)
    assert (listing["layout"], listing["year"], len(listing["meetings"])) == ("table", 2026, 4)
    council, relative, postponed, supplementary = listing["meetings"]
    assert council["start"] == "2026-12-16T10:00:00+13:00"
    assert council["documents"][0]["url"] == BASE + "Open/2026/12/HCC_16122026_MIN_8511_AT.PDF"
    assert (council["documents"][0]["type"], council["documents"][0]["size"]) == ("minutes", "344.7KB")
    assert relative["start"] is None and relative["time_text"].startswith("at the conclusion of")
    assert (postponed["status"], postponed["status_text"]) == ("postponed", "POSTPONED TO TUESDAY 28 APRIL 2026")
    assert postponed["utc_offset"] == "+12:00" and postponed["location"] is None
    assert supplementary["entry_type"] == "supplementary"
    slashes = ic.parse_listing(SLASH, "https://infocouncil.dunedin.govt.nz/")["meetings"]
    assert slashes[0]["date"] == "2026-12-07" and slashes[0]["start"] is None, "7 December, not 12 July"


def test_card_layout_and_cancelled() -> None:
    listing = ic.parse_listing(CARDS, "https://christchurch.infocouncil.biz/")
    assert (listing["layout"], listing["year"]) == ("cards", 2024)
    assert listing["livestream_page"] == "https://councillive.ccc.govt.nz/live-stream"
    first, timed, released, after = listing["meetings"]
    assert (first["status"], first["status_text"], first["start"]) == ("cancelled", "Meeting Cancelled", None)
    assert first["documents"], "a cancelled meeting keeps its agenda link"
    assert timed["status"] == "cancelled" and timed["start"] == "2024-09-26T18:00:00+12:00"
    assert released["entry_type"] == "released_document" and released["location"] is None
    assert after["status"] is None and after["time_text"] == "After the Board Meeting"
    kinds = {d["type"] for m in listing["meetings"] for d in m["documents"]}
    assert "agenda" in kinds and "minutes" in kinds


def test_status_words() -> None:
    def status(when="", place="", title="Council"):
        return ic._meeting("1 Dec 2026", when, title, place, [])
    assert status(place="MEETING CANCELLED")["status"] == "cancelled"
    assert status(place="MEETING CANCELLED")["location"] is None
    assert status(when="7:15 pm (rescheduled from 17 February 2026)")["status"] is None
    assert status(when="10am (postponed from 3 November)")["status"] is None
    assert status(when="Not cancelled")["status"] is None


def test_time_column_words_are_returned() -> None:
    record = ic._meeting("1 Dec 2026", "11 am Example Applicant Liquor", "District Licensing Committee", "", [])
    assert record["start"] and record["time_note"] == "Example Applicant Liquor"
    record = ic._meeting("1 Dec 2026", "Example Applicant Liquor", "District Licensing Committee", "", [])
    assert record["time_text"] is None and record["time_note"] == "Example Applicant Liquor"


def test_changed_layouts_fail() -> None:
    for broken in (
        TABLE.replace("bpsGridDate", "gridDate"),
        TABLE.replace('class="bpsGridMenuAltItem"', 'class="newRow"'),
        TABLE.replace('class="bpsGridMinutes"', 'class="bpsGridRecord"'),
        TABLE.replace("16 Dec 2026", "Wed 16 December"),
        TABLE.replace('id="pnlMenu"', 'id="results"'),
        TABLE.replace("ddlYear", "yearPicker"),
        TABLE.replace("</table>", "<a href=\"javascript:__doPostBack('grdMenu','Page$2')\">2</a></table>"),
        TABLE.replace("RedirectToDoc.aspx?URL=Open", "RedirectToDoc.aspx?URL=https://elsewhere.example/Open"),
        show_year(TABLE, 2025),
        CARDS.replace("meeting-row", "meeting-item"),
        CARDS.replace("Agenda (HTML/PDF)", "Pānui"),
        CARDS.replace("paper-items", "paper-list"),
        "<html><body>Sign in</body></html>",
    ):
        raises_layout(lambda page=broken: ic.parse_listing(page, BASE))
    code, payload, _ = run("meetings", "--council", "hutt city", pages=lambda url, form: "<html>New site</html>")
    assert code == 6 and payload["error"]["type"] == "schema_failure" and payload["results"] == []


def test_agenda_titles() -> None:
    index = ic.agenda_index_url(BASE + "Open/2026/12/X_AGN_1_AT_WEB.htm")
    assert index == BASE + "Open/2026/12/X_AGN_1_AT_BMK.htm"
    assert ic.agenda_index_url(BASE + "Open/2026/12/X_AGN_1_AT.PDF") is None
    items = ic.parse_agenda_index(AGENDA, index)
    titles = [item["title"] for item in items]
    assert titles[1] == "4. Regional Joint WMMP Implementation Update: Joint HDC–NCC Roles, year two quarter one"
    assert "Recommendation" not in titles and "Contents" not in titles
    attachment = "<a href='X.htm#PDF3_Attachment_1_1' class='bpsNavigationListItem'>Submission - Example Person</a>"
    assert ic.parse_agenda_index(AGENDA.replace("</ul>", attachment + "</ul>"), index) == items
    leaked = AGENDA.replace(">Reports<", ">Council Agenda \x079 December 2026 \x07 \x07 8\tReports<")
    assert ic.parse_agenda_index(leaked, index)[0]["title"] == "8 Reports"
    raises_layout(lambda: ic.parse_agenda_index("<html></html>", index))
    raises_layout(lambda: ic.parse_agenda_index(AGENDA.replace("PDF", "Doc"), index))


def test_blocked_council_is_named() -> None:
    def pages(url, form):
        return nzfetch.Blocked("HTTP 403") if "hastings" in url else TABLE
    code, payload, _ = run("meetings", "--council", "hastings", "--council", "hutt-city", "--from", "2026-12-18", pages=pages)
    meta = payload["meta"]
    assert code == 0 and payload["results"] == [] and meta["complete"] is False
    assert [item["council"] for item in meta["checked"]] == ["hutt-city"]
    assert [item["council"] for item in meta["failed"]] == ["hastings"]
    assert any("Not checked: Hastings District Council" in warning for warning in meta["warnings"])
    human = io.StringIO()
    with contextlib.redirect_stdout(human):
        cli.print_human("meetings", payload)
    assert "No meetings found" in human.getvalue()
    assert "Checked: Hutt City Council" in human.getvalue() and "Hastings District Council" in human.getvalue()
    code, payload, _ = run("meetings", "--council", "hastings", pages=pages)
    assert code == 4 and payload["error"]["type"] == "blocked"


def test_rate_limit_stops_that_site_family() -> None:
    limited = nzfetch.RateLimited("HTTP 429", retry_after="60")
    code, payload, calls = run("meetings", "--council", "hastings", "--council", "napier", "--council", "dunedin",
                               pages=lambda url, form: SLASH if "dunedin" in url else limited)
    assert code == 0 and len(calls) == 2, "napier shares hastings' host, so it is not asked"
    assert [item["retry_after"] for item in payload["meta"]["failed"]] == ["60", "60"]


def test_redirected_council() -> None:
    code, payload, _ = run("meetings", "--council", "napier", pages=lambda url, form: ("<html></html>", "https://new.example/portal/"))
    assert code == 6 and "changed platform" in payload["error"]["message"]


def test_summer_gap_is_not_cancelled() -> None:
    code, payload, _ = run("meetings", "--council", "hutt-city", "--from", "2026-12-20", pages=lambda url, form: TABLE)
    assert code == 0 and payload["results"] == [] and payload["meta"]["complete"]
    assert cli.SUMMER_NOTE in payload["meta"]["warnings"] and cli.LISTING_NOTE in payload["meta"]["warnings"]
    january = datetime(2027, 1, 25, 9, 0, tzinfo=ic.NZ)
    _, payload, _ = run("coverage", "--council", "hutt-city", pages=lambda url, form: TABLE, now=january)
    assert payload["results"][0]["status"] == "working", "the summer break does not make a council stale"
    march = datetime(2027, 3, 25, 9, 0, tzinfo=ic.NZ)
    _, payload, _ = run("coverage", "--council", "hutt-city", pages=lambda url, form: TABLE, now=march)
    assert payload["results"][0]["status"] == "stale"


def test_new_year_reads_last_year() -> None:
    def pages(url, form):
        if "ddlYear=2025" in form:
            return show_year(TABLE, 2025).replace("Dec 2026", "Dec 2025").replace("Oct 2026", "Oct 2025").replace("Apr 2026", "Apr 2025")
        return no_rows(TABLE)
    january = datetime(2026, 1, 8, 9, 0, tzinfo=ic.NZ)
    _, payload, calls = run("meetings", "--council", "hutt-city", pages=pages, now=january)
    assert [m["date"] for m in payload["results"]] == ["2025-12-16", "2025-12-15"] and len(calls) == 2
    assert payload["meta"]["checked"][0]["years_read"] == [2025, 2026]
    _, payload, _ = run("coverage", "--council", "hutt-city", pages=pages, now=january)
    assert payload["results"][0]["newest_meeting"] == "2025-12-16"
    code, payload, _ = run("meetings", "--council", "hutt-city", "--from", "2025-12-01", pages=lambda url, form: TABLE)
    assert code == 6, "the site ignoring the year filter must not pass as last year's list"


def test_years_outside_the_list() -> None:
    code, payload, _ = run("meetings", "--council", "hutt-city", "--from", "2010-01-01", "--to", "2010-12-31", pages=lambda url, form: TABLE)
    assert code == 0 and payload["meta"]["complete"] is False and payload["meta"]["checked"][0]["years_not_listed"] == [2010]


def test_filters_and_limits() -> None:
    page = lambda url, form: TABLE  # noqa: E731
    _, payload, _ = run("meetings", "--council", "lower hutt", "--committee", "turaru", "--from", "2026-01-01", pages=page)
    assert [m["status"] for m in payload["results"]] == ["postponed"]
    _, payload, _ = run("meetings", "--council", "hutt-city", "--from", "2026-01-01", "--limit", "2", pages=page)
    assert payload["meta"]["total_matches"] == 4 and payload["meta"]["returned"] == 2 and not payload["meta"]["complete"]
    for argv, expected in (
        (("meetings", "--council", "atlantis"), 2),
        (("meetings", "--council", "southland regional council"), 2),
        (("meetings", "--council", "auckland"), 7),
        (("meetings", "--council", "hutt-city", "--committee", "zzz"), 2),
        (("meetings", "--from", "2026-02-30"), 2),
        (("meetings", "--from", "2026-02-02", "--to", "2026-01-01"), 2),
        (("meetings", "--from", "2020-01-01"), 2),
        (("search", " "), 2),
        (("search",), 2),
    ):
        code, payload, _ = run(*argv, pages=page)
        assert code == expected and payload["results"] == [], (argv, code)


def test_search() -> None:
    def pages(url, form):
        return AGENDA if url.endswith("_BMK.htm") else SLASH
    code, payload, calls = run("search", "wmmp napier", "--council", "dunedin", "--from", "2026-01-01", pages=pages)
    found = payload["meta"]["search"]
    assert code == 0 and {r["item_title"] for r in payload["results"]} == {"5. Napier WMMP Implementation Update: year two, quarter one"}
    assert found["agendas_searched"] == len(calls) - 1 == len(payload["results"])
    assert len(found["pdf_only_not_searched"]) == 1 and payload["meta"]["complete"] is False
    assert any("only as PDF" in warning for warning in payload["meta"]["warnings"])
    _, payload, _ = run("search", "wmmp", "--council", "dunedin", "--from", "2026-01-01", "--max-agendas", "1", pages=pages)
    assert payload["meta"]["search"]["agendas_beyond_limit"] == 1
    for query in ("year-two", '"year two"', "Year \u2018Two\u2019"):
        _, same, _ = run("search", query, "--council", "dunedin", "--from", "2026-01-01", pages=pages)
        assert same["results"], query
    for query in ("---", "\u0432\u043e\u0434\u0430"):
        assert run("search", query, "--council", "dunedin", pages=pages)[0] == 2, query
    code, payload, _ = run("search", "annual report", "--council", "hutt-city", "--from", "2026-12-16", "--to", "2026-12-16", pages=lambda url, form: TABLE)
    assert code == 0 and payload["results"] == [] and payload["meta"]["complete"] is False, payload["meta"]
    assert any("no agenda link" in warning for warning in payload["meta"]["warnings"]), payload["meta"]["warnings"]
    _, payload, _ = run("search", "wmmp", "--council", "hutt-city", "--from", "2026-01-01", pages=lambda url, form: TABLE)
    assert payload["results"] == [] and payload["meta"]["search"]["agendas_searched"] == 0 and not payload["meta"]["complete"]
    code, payload, _ = run("search", "wmmp", "--council", "dunedin", "--from", "2026-12-01", "--to", "2026-12-05",
                           pages=lambda url, form: "<html></html>" if "_BMK" in url else SLASH)
    assert code != 0, "an unreadable agenda must not look like no matches"


def main() -> int:
    result = audit_skill(SKILL)
    if result["ok"]:
        for name, check in list(globals().items()):
            if name.startswith("test_"):
                check()
                result["checks"].append(name)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
