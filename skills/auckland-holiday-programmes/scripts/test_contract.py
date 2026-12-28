#!/usr/bin/env python3
"""Exercise the directory and centre lookups offline."""
from datetime import date, datetime
from unittest.mock import patch

import cli
from smoke_test import INDEX, PANEL, ROOT, TODAY, fixtures
from contract_test import run_contract_test

ARGS = ("--centre", "east coast")


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        assert tz is cli.NZ
        return cls(TODAY.year, TODAY.month, TODAY.day, tzinfo=tz)


def check(code, args=ARGS, index=INDEX, panel=PANEL):
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_text", side_effect=[index, panel]):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == cli.OWNER
    if code:
        assert data["results"] == []
    return data


def checks():
    fixtures()
    url = cli.INDEX
    alternate = url.removesuffix("/")
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (INDEX.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            result = cli.lookup([])
        assert result.get("error", {}).get("code", 0) == expected, result

    directory = check(0, ())
    assert directory["meta"]["directory_count"] == 2 and directory["meta"]["paging_complete"]
    assert directory["meta"]["source_url"] == cli.INDEX
    result = check(0)
    assert result["meta"]["source_url"] == directory["results"][0]["url"].split("#")[0]
    assert result["meta"]["latest_data"] == "2026-12-21"
    assert result["meta"]["returned"] == 1
    assert check(0, ("--centre", "Brōwn’s–Bay"))["results"] == result["results"]
    damaged = INDEX.replace("Newbury Street, Ōtara", "")
    for args in ((), ARGS):
        partial = check(0, args, index=damaged)
        assert partial["meta"]["skipped"] == ["Ōtara Pool and Leisure Centre"]
        assert partial["meta"]["skipped_count"] == 1 and not partial["meta"]["paging_complete"]
        assert len(partial["results"]) == 1
    check(6, ("--centre", "Otara"), index=damaged)
    check(6, panel=PANEL.replace("8am", "<del>8am</del>"))
    closed = PANEL.replace("<h3>Hours", "<p>East Coast Bays Leisure Centre is <strong>temporarily closed</strong>"
                           " until Winter 2027.</p><p>We plan to relocate to Example.</p><h3>Hours")
    detail = check(0, panel=closed.replace(".pdf", ".doc"))
    row, = detail["results"]
    assert "Winter 2027" in row["closure_notice"] and "plan to relocate" in row["closure_notice"]
    assert all(row[k] is None for k in ("start", "end", "hours", "schedule_url", "enrolment_channel"))
    assert detail["meta"]["latest_data"] is None and detail["meta"]["date_basis"] == "unknown"
    check(6, panel=closed.replace("Leisure Centre is", "Pool is"))
    for term in ("", "leisure", "nonexistent"):
        check(2, ("--centre", term))
    check(2, ("--invalid",))
    check(6, panel=PANEL.replace('</html>', '<a href="?page=2">Next</a></html>'))
    check(6, index=INDEX.replace('</html>', '<a href="/locations?type=kids&amp;page=2">2</a></html>'))
    withdrawn = PANEL.replace("we only accept enrolments in-person", "<del>we only accept enrolments in-person</del>")
    assert check(0, panel=withdrawn)["results"][0]["enrolment_channel"] is None
    # A missing card title must not make an ambiguous suburb look unique.
    incomplete = INDEX.replace("Ōtara Pool and Leisure Centre", "").replace("Newbury Street, Ōtara", "Browns Bay")
    check(6, ("--centre", "Browns Bay"), index=incomplete)
    for bad in (INDEX[:-7], INDEX.replace("card-title", "name", 1), '<a rel = "alternate next">' + INDEX):
        check(6, index=bad)
    for old, new in (("Monday", "Wednesday"), ("Hours", "Access"), ("8am", "?"),
                     ("2026-2027.pdf", "2025-2026.pdf"), ("2026-27", "2026-28"),
                     (".pdf", ".doc"), ("East Coast Bays", "Howick")):
        check(6, panel=PANEL.replace(old, new, 1))
    check(6, panel=PANEL.replace("East Coast Bays Summer", "East Beach Summer"))
    check(6, panel=PANEL.replace("east-coast-bays-summer", "east-beach-summer"))
    address = INDEX.replace("East Coast Bays Leisure Centre", "Moana Nui-a-Kiwa Pool and Leisure Centre")
    moana = PANEL.replace("East Coast Bays Leisure Centre", "Moana Nui-a-Kiwa Pool and Leisure Centre")
    moana = moana.replace("East Coast Bays Summer", "Moana Nui-a- Kiwa Summer").replace("east-coast-bays-", "moana-nui-")
    assert check(0, ("--centre", "Moana"), address, moana)["results"][0]["schedule_title"].startswith("Moana")
    for panel in (PANEL.replace("summer holidays", "spring holidays"), PANEL.replace("<li>", "<p>")):
        row = check(0, panel=panel)["results"][0]
        assert row["enrolment_channel"] is None and row["enrolment_note"]
    assert check(0, ("--centre", "East–Coast"))["results"] == result["results"]
    with patch(__name__ + ".TODAY", date(2027, 1, 30)):
        assert "Expired" in check(0)["meta"]["warning"]
    check(4, index=cli.nzfetch.Blocked("403"))
    limited = check(4, panel=cli.nzfetch.RateLimited("429", retry_after="30"))
    assert limited["error"]["retry_after"] == "30"
    check(5, panel=cli.nzfetch.FetchError("timeout"))


def check_empty():
    empty = INDEX.split("</h2>")[0] + "</h2></section></html>"
    placeholders = ('</div></div><div data-content-element-type-alias="relatedPagesBlockElement">'
                    '<div class="pattern-card-2-row m-b-3"><div class="card"></div></div></div></div></div>')
    for grid in (empty, empty.replace("</section>", placeholders + "</section>")):
        for args in ((), ARGS):
            data = check(0, args, index=grid)
            assert not data["results"] and "None listed" in data["meta"]["warning"]
            assert data["meta"]["latest_data"] is None and data["meta"]["directory_count"] == 0
    check(6, (), index=empty.replace("</section>", "<div class='unrecognised'></div></section>"))
    for bad in (INDEX.replace("card-inner-wrap", "renamed"), empty.replace("</section>", "Unavailable</section>")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    checks()
    raise SystemExit(run_contract_test(ROOT))
