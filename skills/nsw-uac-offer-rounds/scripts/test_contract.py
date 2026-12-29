#!/usr/bin/env python3
"""Offline checks for round labels, cutoffs, dates, partial rows and errors."""
from datetime import datetime
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    january = fixture("--round", "January")["results"]
    for term in ("Jan Round 1", "Jān–R1 2027", "‘JAN’ 2027", january[0]["label"]):
        assert fixture("--round", term)["results"] == january
    september = dict(round="September Round 1", offers_released="2026-09-10", label="September Round 1")
    assert cli.matches_round(september, "sept 2026")
    for term in ("Jan Round 1 2026", "Jan R10", "Jan 2026"):
        assert fixture("--round", term)["error"]["code"] == 2
    assert fixture("--round", "June", final=cli.URL + "/maintenance")["error"]["code"] == 6
    note = ("<p>Note that you are unable to change your preferences in your application "
            "between each offer round's deadline for changing preferences and the release of offers.</p>")
    named = PAGE.replace("January Round 1", "January Round 1: Main Offer Round")
    assert fixture("--round", "Main Offer Round", page=named)["results"][0]["round"] == "January Round 1"
    main = fixture("--round", "Main Offer Round", page=named)["results"]
    for term in ("Main Offer Round 2027", main[0]["label"] + " 2027"):
        assert fixture("--round", term, page=named)["results"] == main
    assert fixture("--round", "Main Offer Round 2026", page=named)["error"]["code"] == 2
    for withdrawn in (note.replace("<p>", "<p hidden>"), "<del>" + note + "</del>"):
        assert "unable to change" not in fixture(page=PAGE.replace("<details", withdrawn + "<details"))["meta"]["notice"]
    assert "unable to change" in fixture(page=PAGE.replace("<details", note + "<details"))["meta"]["notice"]
    assert "unable to change" not in fixture()["meta"]["notice"]
    for value in ("", "none", "January Round 10"):
        assert fixture("--round", value)["error"]["code"] == 2
    for page in ("", PAGE[:-10], PAGE.replace("</html>", '<a rel="next"></a></html>'),
                 PAGE.replace("</html>", '<a rel="nofollow next">Next</a></html>'),
                 PAGE.replace("11.59pm", "noon", 1), PAGE.replace("Sydney", "Darwin"),
                 PAGE.replace("Upload PDF", "Upload all"), PAGE.replace("<tbody>", "<tbody hidden>"),
                 PAGE.replace("</tr>", "", 2), PAGE.replace("2027*", "2027"),
                 PAGE.replace("semester 1", "semester 2"), PAGE.replace("7.30am", "8am")):
        assert fixture(page=page)["error"]["code"] == 6
    assert "have passed" in fixture(now=datetime(2027, 3, 2))["meta"]["notice"]
    assert fixture(now=datetime(2025, 12, 31))["error"]["code"] == 6
    for value in ("", "Tue 1 Jun 2026", "Mon 29 Jun 2026", "<s>Mon 1 Jun 2026</s>"):
        bad = fixture(page=PAGE.replace("Mon 1 Jun 2026", value))
        assert bad["meta"]["partial"] and bad["meta"]["skipped_count"] == 1
        assert bad["meta"]["skipped"][0]["position"] == 1 and len(bad["results"]) == 2
    january = next(line for line in PAGE.splitlines() if "January Round 1" in line)
    commented = fixture(page=PAGE.replace(january, "<!--\n" + january + "\n-->"))
    assert [r["round"] for r in commented["results"]] == ["July Round 1", "March Round 1"]
    assert commented["meta"]["total"] == 2 and not commented["meta"]["partial"]
    for style in ("display : none;", "DISPLAY: NONE !important", "visibility : hidden"):
        hidden = january.replace("<tr>", f'<tr style="{style}">')
        data = fixture(page=PAGE.replace(january, hidden))
        assert data["results"] == commented["results"] and data["meta"]["partial"]
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0]["position"] == 2
    for name in ("July Round 1", "March Round 1"):
        copied = next(line for line in PAGE.splitlines() if name in line)
        dup = fixture(page=PAGE.replace(copied, copied * 2))
        assert dup["meta"]["skipped_count"] == 2 and dup["meta"]["returned"] == 2
    missing = fixture("--round", "July", page=PAGE.replace("Mon 1 Jun 2026", ""))
    assert missing["error"]["code"] == 6 and missing["meta"]["partial"]
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            data = cli.lookup(["--json"])
        assert data["error"]["code"] == code and data["results"] == []
        if exc.retry_after:
            assert data["error"]["retry_after"] == "20"


def check_empty():
    import io
    import json
    from contextlib import redirect_stdout, redirect_stderr
    from unittest.mock import patch
    import cli

    import re
    partial = PAGE.replace("Mon 1 Jun 2026", "")
    blank = re.sub(r"<tbody[^>]*>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    for empty, message in ((blank, "Incomplete offer rows"), (partial, "Skipped")):
        for flags in (["--json"], []):
            out = io.StringIO()
            with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL)), redirect_stdout(out), redirect_stderr(out):
                assert cli.main(["--round", "July", *flags]) == 6, out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert message in out.getvalue()


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    tests()
    print("[PASS] UAC rounds, headers, partial rows, dates and transport errors")
    raise SystemExit(run_contract_test(ROOT))
