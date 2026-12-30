#!/usr/bin/env python3
"""Check date groups, conflicts, omissions and failure envelopes offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/calendar.html").read_text(encoding="utf-8")


def query(*args, page=PAGE, code=0):
    out = io.StringIO()
    with patch.object(cli, "read_source", side_effect=[page]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def check():
    full = query("--month", "2025-06")
    meta = full["meta"]
    assert meta["calendar_total"] == meta["total"] == 3 and meta["number_conflicts"] == 1
    assert meta["all_dates_past"] and meta["latest_data"] == "2025-05-14" and meta["paging_complete"]
    second = query("--case", "sc 902/2024")["results"][0]
    assert second["start_date"] == "2025-06-03" and second["end_date"] == "2025-06-05"
    for label in ("SC 903/2024", "SC 90/2024"):
        row, = query("--case", label)["results"]
        assert row["case_number"] is None and row["start_date"] == "2025-06-11"
    assert cli.hearing_dates("Monday 2 June - Tuesday 3 June 2025", "June 2025")[1] == "2025-06-03"
    for flag, value in (("--case", "SC 1/2000"), ("--case", ""), ("--month", "2025-13"),
                        ("--month", "2025-02"), ("--party", "unknown")):
        query(flag, value, code=2)
    for page in ("", PAGE[:-11], PAGE.replace("</main>", '<a rel="next"></a></main>'),
                 PAGE.replace("June 2025", "April 2025", 1), PAGE.replace("May 2025", "May 2099"),
                 PAGE.replace("h3", "h4"),
                 PAGE.replace("Case number", "No.", 1),
                 PAGE.replace("<h3><span>Wednesday", "<h4><span>Wednesday")):
        query(page=page, code=6)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="70"), code=4)
    assert limited["error"]["retry_after"] == "70"


def check_case_lookup():
    expected = query("--case", "SC 902/2024")["results"]
    for number in ("sc902/2024", "“SC–902 / 2024”", "SC  902/ 2024"):
        assert query("--case", number)["results"] == expected
    for number in ("902/2024", "SC 9 02/2024", "SC902/24", "SC 902–2024"):
        query("--case", number, code=2)
    assert cli.hearing_dates("Tuesday 3–Thursday 5 June 2025", "June 2025")[1] == "2025-06-05"


def check_damaged_cases():
    whole = query()["results"]
    for old, new in (("SC 90/2024", ""), ("Wednesday", "Thursday"),
                     ("SC 903/2024", "SC �/2024"), ("SC 903/2024", "<del>SC 903/2024</del>")):
        bad = PAGE.replace(old, new)
        doc = query(page=bad)
        assert doc["results"] == whole[:2]
        meta = doc["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["calendar_total"] == 3
        assert "June 2025" in meta["skipped"][0] and meta["skipped"][0] in meta["warning"]
        miss = query("--case", "SC 903/2024", page=bad, code=6)
        assert miss["meta"]["skipped"] == meta["skipped"]
    for broken in (PAGE.replace("SC 901/2024</a>", "unknown</a>"), PAGE.replace("Case name", "Other", 1)):
        doc = query(page=broken)
        assert doc["results"] == whole[1:] and "SC 901/2024" in doc["meta"]["skipped"][0]
    query(page=PAGE.replace("</main>", "<h5>Case name</h5></main>"), code=6)
    for bad in (PAGE.replace("Tuesday", "Monday"), PAGE.replace("902/2024", "901/2024")):
        doc = query(page=bad)
        assert doc["results"] == whole[2:] and doc["meta"]["skipped_count"] == 2
        assert len(set(doc["meta"]["skipped"])) == 2
    query(page=PAGE.replace("SC ", "?? "), code=6)


def check_ambiguous_pair():
    # A broken summary does not make the other occurrence unique.
    page = PAGE.replace("902/2024", "901/2024").replace("SC 901/2024</a>", "unknown</a>", 1)
    doc = query(page=page)
    assert doc["results"] == query()["results"][2:]
    assert doc["meta"]["skipped_count"] == 2 and doc["meta"]["calendar_total"] == 3
    query("--case", "SC 901/2024", page=page, code=6)


def check_inactive_entries():
    whole = query()["results"]
    for old, new in (("<span>Wednesday", "<span hidden>Wednesday"),
                     ("<span>Wednesday", '<span class="hidden">Wednesday'),
                     ("<span>SC 903", '<span style="display: none">SC 903'),
                     ('<a href="/cases/third"', '<a hidden href="/cases/third"')):
        doc = query(page=PAGE.replace(old, new))
        assert doc["results"] == whole[:2] and doc["meta"]["skipped_count"] == 1
    start = PAGE.index("<p><strong><br>")
    end = PAGE.index("<h3><span>Wednesday")
    commented = PAGE[:start] + "<!--" + PAGE[start:end] + "-->" + PAGE[end:]
    assert query(page=commented)["results"] == whole[::2]


def check_redirects():
    body = PAGE.encode()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(io.StringIO()):
            return cli.main(["--json"])

    assert read(lambda url: url + "/") == 0
    assert read(lambda url: url + "/maintenance") == 6
    assert read(lambda url: url, b"") == 6


if __name__ == "__main__":
    check_redirects()
    check_case_lookup()
    check_damaged_cases()
    check_ambiguous_pair()
    check_inactive_entries()
    import re
    blank = re.sub(r"<h3>.*?</div>", "</div>", PAGE, flags=re.S)
    query(page=blank.replace("</html>", "<a rel='next'></a></html>"), code=6)
    july = blank.replace("June 2025", "July 2025")
    index = re.search(r'<span class="table-of-contents__link-text">.*?</span>', july)[0]
    panel = july[july.index('<span class="accordion'):july.index("</main>")].replace("content-1", "content-2")
    mixed = PAGE.replace("<p class=", index + "<p class=", 1).replace("</main>", panel + "</main>")
    assert query(page=blank)["results"] == []
    query(page=blank.replace("</main>", "Unable to load</main>"), code=6)
    with patch.object(cli, "read_source", return_value=blank), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No hearings listed" in out.getvalue()
    partial = query(page=mixed)
    assert partial["results"] == query()["results"]
    assert partial["meta"]["partial"] and "July 2025" in partial["meta"]["warning"]
    assert query("--month", "2025-07", page=mixed)["results"] == []
    query("--month", "2025-08", page=mixed, code=6)
    assert query("--case", "SC 902/2024", page=mixed)["results"]
    query(page=mixed.replace("July 2025", "Nonsense"), code=6)
    check()
    raise SystemExit(run_contract_test(SKILL))
