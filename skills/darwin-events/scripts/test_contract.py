#!/usr/bin/env python3
"""Offline council calendar tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, SKILL, fixture


def invoke(*args, pages=(PAGE,), code=0):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
            cli, "fetch_page", side_effect=pages), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.ZONE)
        assert cli.main(["--date", "2027-01-07", *args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke("--find", "LIBRARY")
    assert data["meta"]["total_listings"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["title"] == "Arts & crafts"
    labels = ('<div class="field field--name-field-event-category field__items">'
              '<div class="field__item">Children &amp; Family</div>\n'
              '<div class="field__item">Free Event</div></div>')
    preview = '<div class="field field--name-body field__item"><p>Holiday closure &amp; restart</p></div>'
    tagged = PAGE.replace("<h3>", labels + "<h3>", 1).replace("</h3>", "</h3>" + preview, 1)
    result = invoke("--find", "‘Frēe–event’", pages=[tagged])
    row, = result["results"]
    assert row["categories"] == ["Children & Family", "Free Event"]
    assert row["preview"] == "Holiday closure & restart" and row["title"] == "Arts & crafts"
    assert invoke(pages=[tagged])["results"][1]["categories"] == []
    linked = tagged.replace("Free Event", '<a href="/events">Free Event</a>')
    assert invoke("--find", "Frēe Event", pages=[linked])["results"] == [row]
    assert invoke("--find", "Children", pages=[linked])["results"] == [row]
    with patch.object(cli, "fetch_page", return_value=tagged), patch.object(
            cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.ZONE)
        assert cli.main(["--date", "2027-01-07", "--find", "Free Event"]) == 0
    assert "Children & Family" in out.getvalue() and "Holiday closure & restart" in out.getvalue()
    invoke("--find", "unknown", code=2)
    invoke("--find", " ", code=2)
    invoke("--days", "8", code=2)
    invoke("--date", "2025-01-01", code=2)
    invoke("--date", "2027-02-31", code=2)
    empty = (SKILL / "tests/fixtures/empty.html").read_text()
    date_args = ["--date", "2036-12-01"]
    with patch.object(cli, "fetch_page", return_value=empty), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.ZONE)
        assert cli.main(date_args) == 0
    assert "No events listed" in out.getvalue()
    marker = empty.split("</form>")[1].split("</html>")[0].strip()
    for replacement in (f"<!--{marker}-->", f"<script>{marker}</script>", marker + "Unable to load",
                        marker + "<a rel='next'>Next</a>"):
        invoke(*date_args, pages=[empty.replace(marker, replacement)], code=6)
    invoke(pages=[PAGE.replace("</html>", marker + "</html>")], code=6)
    result = invoke(*date_args, pages=[empty])
    assert result["results"] == [] and "No events listed" in result["meta"]["note"]
    assert invoke(*date_args, "--find", "Library", pages=[empty])["results"] == []
    invoke(*date_args, pages=[empty.replace("</html>", '<a rel="next">Next</a></html>')], code=6)
    invoke(*date_args, pages=[empty.replace(marker, "Service unavailable")], code=6)
    invoke(*date_args, pages=[empty.replace(marker, "<template>" + marker + "</template>")], code=6)
    invoke(pages=[empty], code=6)
    invoke(pages=[PAGE.replace("</html>", '<a rel="next">Next</a></html>')], code=6)
    extra = '<a href="?filter=events&amp;page=1">More</a></html>'
    invoke(pages=[PAGE.replace("</html>", extra)], code=6)
    invoke(*date_args, pages=[empty.replace("</html>", extra)], code=6)
    # A rewritten URL may reorder parameters, but cannot lose either date.
    end = "field_date_smart_end_value=2036-12-02"
    start = "field_date_smart_value=2036-12-01"
    for suffix, code in (("/?" + end + "&" + start, 0), ("?" + start, 6), ("", 6),
                         ("?" + start + "&" + end + "&page=1", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "", cli.PAGE + suffix)), \
                patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.ZONE)
            assert cli.main([*date_args, "--json"]) == code, out.getvalue()
    for bad in ("", PAGE[:-8], PAGE.replace("2027-01-08", "2027-01-09"), PAGE.replace("07 Jan", "09 Jan"),
                PAGE.replace("09:30", "10:30"), PAGE.replace("whats-on/", "unexpected/"),
                PAGE.replace(cli.ROW, "", 1), PAGE.replace(cli.DAY, "", 1)):
        invoke(pages=[bad], code=6)

    bad_date = PAGE.replace("07 Jan", "32 Jan", 1)
    result = invoke(pages=[bad_date])
    assert [r["title"] for r in result["results"]] == ["Weekly activity"]
    skipped, = result["meta"]["skipped"]
    assert skipped["listed_date"] is None and skipped["title"] == "Arts & crafts"
    invoke("--find", "Library", pages=[bad_date], code=6)
    invoke(pages=[PAGE.replace("07 Jan", "32 Jan")], code=6)

    for old, new in (('class="address"', 'class="other"'), ('<time datetime="', '<time datetime="bad'),
                     ("makers", "new/thing"), ("09:30", "08:00")):
        broken = PAGE.replace(old, new, 1)
        result = invoke("--find", "Weekly", pages=[broken])
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"][0]["title"] == "Arts & crafts"
        assert result["results"][0]["title"] == "Weekly activity"
        invoke("--find", "Library", pages=[broken], code=6)

    base = "?field_date_smart_value=2027-01-07&amp;field_date_smart_end_value=2027-01-08&amp;page="
    active = '<nav class="pager"><a href="' + base + '{}" title="Current page"></a>'
    nav = active.format(0) + f'<a href="{base}1" title="Go to next page" rel="next"></a></nav>'
    first = PAGE.replace("</html>", nav + "</html>")
    last = PAGE.replace("</html>", active.format(1) + "</nav></html>")
    with patch.object(cli, "SIZE", 2):
        second = last.replace("makers", "other").replace("movement", "play")
        data = invoke(pages=[first, second])
        assert len(data["results"]) == 4 and len(data["meta"]["pages"]) == 2
        part = invoke(pages=[first.replace('class="address"', 'class="other"', 1), second])
        assert len(part["results"]) == 3 and part["meta"]["skipped_count"] == 1
        repeated = invoke(pages=[first, last])
        assert repeated["meta"]["partial"] and repeated["meta"]["skipped_count"] == 2
        assert len(repeated["results"]) == 2

        invoke(pages=[first, first], code=6)
        invoke(pages=[PAGE], code=6)
        invoke(pages=[first.replace('rel="next"', '')], code=6)
        invoke(pages=[first, cli.nzfetch.FetchError("timeout")], code=5)
    with patch.object(cli, "SIZE", 3):
        # A tie at the page boundary repeats one library and hides another.
        def extend(page):
            return page.replace("2027-01-08", "2027-01-10")
        head, one, two = extend(last).split(cli.ROW)
        repeated_card, nav_end = two.split('<nav')
        repeat = repeated_card.replace("07 Jan", "08 Jan")
        later = one.replace("makers", "other").replace("07 Jan", "09 Jan")
        overlap = head + cli.ROW + repeat + cli.ROW + later + '<nav' + nav_end
        week = extend(first).replace(repeated_card, repeat)
        week = week.replace(one, one + cli.ROW + one.replace("makers", "early"))
        daily = PAGE
        daily = daily.replace("2027-01-08", "2027-01-09").replace("2027-01-07", "2027-01-08")
        daily = daily.replace("07 Jan", "08 Jan").replace("makers", "missing")
        fixed = invoke("--days", "3", pages=[week, overlap, daily])
        assert [r["url"].split("/")[-1] for r in fixed["results"]] == ["makers", "early", "missing", "movement", "other"]
        assert fixed["meta"]["rechecked_dates"] == ["2027-01-08"]
        assert not fixed["meta"]["partial"]
        invoke("--days", "3", pages=[week, overlap, daily.replace("movement", "different")], code=6)
    invoke(pages=[cli.nzfetch.Blocked("403")], code=4)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="15")], code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    checks()
    raise SystemExit(run_contract_test(SKILL))
