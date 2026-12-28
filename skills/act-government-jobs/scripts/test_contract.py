#!/usr/bin/env python3
"""Offline ACT listing and search checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

MORE = SAMPLE[SAMPLE.index("<a "):SAMPLE.index("</html>")].replace("/example/temporary", "/other/temporary")
MORE = MORE.replace("Example &amp; Support", "Second Role").replace("Example Organisation", "Second Agency")
MORE = MORE.replace("14:59:00", "23:59:00").replace("Level 1", "Level 1 ($75,000 - $90,000)")
BOARD = SAMPLE.replace("</html>", MORE + "</html>")


def invoke(code, args=(), page=BOARD, now=datetime(2027, 1, 6, 15)):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_text", side_effect=[page]):
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    data = invoke(0)
    first, second = data["results"]
    assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    assert first["deadline_passed"] and not second["deadline_passed"]
    assert "$75,000 - $90,000" in second["classification_and_position"]
    assert invoke(0, ["--title", "SUPPORT"])["results"] == [first]
    assert invoke(0, ["--organisation", "second agency"])["results"] == [second]
    for args in (["--title", "unknown"], ["--organisation", "second"], ["--title", " "]):
        invoke(2, args)
    note = '<span class="position-notes-green">Staff only &amp; pay pro rata.</span>'
    annotated = BOARD.replace("</a>", note + "</a>", 1)
    assert invoke(0, page=annotated)["results"][0]["notes"] == "Staff only & pay pro rata."
    assert second["notes"] is None
    formatted = annotated.replace("Staff only &amp; pay pro rata.",
                                  "<span>Staff only</span><br>Pay pro rata.")
    assert invoke(0, page=formatted)["results"][0]["notes"] == "Staff only Pay pro rata."
    # An advert can mention maintenance without the board being down.
    maintenance = annotated.replace("Staff only", "Site under maintenance")
    assert invoke(0, page=maintenance)["results"][0]["notes"].startswith("Site under maintenance")
    broken = BOARD.replace("06 January", "07 January", 1)
    invoke(6, page=broken.replace("/other/", "/example/"))
    stale = invoke(0, page=broken, now=datetime(2027, 1, 7))
    assert "Skipped" in stale["meta"]["warning"] and "deadlines" in stale["meta"]["warning"]
    assert invoke(0, ["--title", "“Sēcōnd–Role”"])["results"] == [second]
    for odd in (BOARD.replace("06 January", "07 January", 1), BOARD.replace(" | PN", " / ", 1),
                BOARD.replace("data-closingDate", "other", 1), annotated.replace("</span>", "")):
        partial = invoke(0, page=odd)
        assert partial["results"] == [second]
        meta = partial["meta"]
        assert meta["skipped"] == 1 and meta["total"] == 2 and meta["returned"] == 1
        assert "Example & Support" in meta["skipped_names"][0] and meta["warning"]
        invoke(6, ["--title", "Support"], page=odd)
    for bad in ("", BOARD[:-20], BOARD.replace('class="position-tile"', "", 1),
                "Temporarily unavailable" + BOARD, BOARD.replace(" | PN", " / "),
                '<a data-closingDate="now"></a>' + BOARD,
                BOARD.replace("/other/", "/example/"), BOARD + '<a rel="next">', SAMPLE + SAMPLE):
        invoke(6, page=bad)
    assert "deadlines" in invoke(0, now=datetime(2027, 1, 7))["meta"]["warning"]
    invoke(6, now=datetime(2026, 11, 30))
    invoke(4, page=cli.nzfetch.Blocked("403"))
    invoke(5, page=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["title", "organisation", "closing_exception", "stale", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


def check_empty():
    # Trimmed to two real empty agency sections from the populated board.
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty-agencies.html").read_text()
    paged = empty.replace("</html>", '<link rel = "nofollow next" href="/more"></html>')
    invoke(6, page=paged)
    url = cli.URL
    for final, code in ((url.rstrip("/") + "/", 0), (url.rstrip("/") + "/maintenance", 6)):
        reply = empty.encode(), "text/html", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            data = cli.lookup([])
        assert data.get("error", {}).get("code", 0) == code
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    invoke(6, page=empty.replace("</html>", '<a href="//www.jobs.act.gov.au/jobs/example">Job</a></html>'))
    invoke(6, page=empty.replace("There are currently no positions available.", "Error"))
    invoke(6, page=empty.replace("</html>", "Under maintenance</html>"))
    invoke(6, page=empty.replace("</html>", '<a rel = "next">Next</a></html>'))
    invoke(6, page=empty.replace("<p>", "<!--<b></b><p>", 1).replace("</html>", "--></html>"))
    invoke(6, page=empty.replace("</html>", '<a href="/jobs/example">Job</a></html>'))


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    raise SystemExit(main())
