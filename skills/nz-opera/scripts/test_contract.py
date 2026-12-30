#!/usr/bin/env python3
"""Check NZ Opera listings offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
INDEX, DETAIL = SAMPLE["index"], SAMPLE["show"]


def invoke(code, *args, index=INDEX, detail=DETAIL, final=None):
    def get(url, **kwargs):
        response = index if url == cli.URL else detail
        if isinstance(response, Exception):
            raise response
        return response.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=get), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime(2027, 6, 3, tzinfo=cli.nztime.NZ)):
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://nzopera.com/")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    show, = invoke(0, "list")["results"]
    assert show["slug"] == "la-traviata" and show["advertised_start"] == "2027-06-02"
    first, second, third = invoke(0, "show", show["slug"])["results"]
    assert first["past_date"] and not second["past_date"]
    assert first["time_label"] == second["time_label"] == "7:30pm" and third["time_label"] == "2:30pm"
    assert third["venue"] == "Kiri Te Kanawa Theatre" and third["venue_note"] == "Tāmaki Makaurau Auckland"
    outside = invoke(0, "show", show["slug"], detail=DETAIL.replace("6 June 2027", "Sunday 11 July"))
    last = outside["results"][-1]
    assert last["outside_advertised_dates"] and last["year_from_index"] and "Conflict" in outside["meta"]["warning"]


def check_titles_and_partial_rows():
    extra = ('<p class="opera_sidebar_details__small">90 minutes (no interval)</p>'
             '<h5 class="opera_sidebar_subhead">DURATION</h5>'
             '<p class="opera_sidebar_details__small">Acknowledgements 2027</p>'
             '<h5 class="opera_sidebar_subhead">LANGUAGE</h5>'
             '<p class="opera_sidebar_details__small">Italian with English surtitles</p>')
    detail = DETAIL.replace("</h5>", "</h5>" + extra)
    titled = INDEX.replace("la-traviata", "opera-2027")
    data = invoke(0, "show", "“La—Trāviata”", index=titled, detail=detail)
    show = data["meta"]["production"]
    assert show["slug"] == "opera-2027" and show["duration"] == "90 minutes (no interval)"
    assert show["language"] == "Italian with English surtitles"
    blank = detail.replace("Italian with English surtitles", "").replace("90 minutes (no interval)", "")
    info = invoke(0, "show", "la-traviata", detail=blank)["meta"]["production"]
    assert info["language"] is None and info["duration"] is None
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["show", "opera-2027"]) == 0
    assert show["duration"] in out.getvalue() and show["language"] in out.getvalue()
    both = INDEX.removesuffix("</html>") + titled
    message = invoke(2, "show", "La traviata", index=both)["error"]["message"]
    assert "opera-2027" in message and "la-traviata" in message
    assert invoke(0, "show", "opera-2027", index=both)["meta"]["production"]["duration"] is None
    broken = both.replace("6 July 2027", "unknown", 1)
    listing = invoke(0, "list", index=broken)
    assert len(listing["results"]) == 1 and "Skipped 1" in listing["meta"]["warning"]
    assert "la-traviata" in listing["meta"]["warning"]
    invoke(6, "show", "la-traviata", index=broken)
    assert len(invoke(0, "show", "opera-2027", index=broken)["results"]) == 3
    invoke(6, "list", index=broken.replace("opera-2027", "la-traviata"))
    block = DETAIL.split('opera_sidebar_container">')[1].split("<h5")[0]
    invalid = block.replace("AUCKLAND", "BAY").replace("_title", "_broken")
    data = invoke(0, "show", "la-traviata", detail=DETAIL.replace("<h5", invalid + "<h5"))
    assert len(data["results"]) == 3 and "BAY" in data["meta"]["warning"]


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_titles_and_partial_rows()
    invoke(0, "list", final=cli.URL.rstrip("/"))
    invoke(6, "list", final="https://nzopera.com/")
    wrapper = '<div class="gb-grid-wrapper gb-grid-wrapper-0bbf6e8d gb-query-loop-wrapper">'
    empty = wrapper + "</div></html>"
    for args in (("list",), ("show", "la-traviata")):
        data = invoke(0, *args, index=empty)
        assert data["results"] == [] and "No productions listed" in data["meta"]["warning"]
    invoke(6, "list", index=wrapper + "</div><p>Service unavailable</p></html>")
    invoke(6, "list", index=wrapper + "</div><p>Under maintenance</p></html>")
    invoke(6, "list", index=wrapper + "</div>" + empty)
    invoke(6, "list", index=wrapper + "unavailable</div></html>")
    invoke(6, "list", index=wrapper + INDEX.replace("gb-query-loop-item", "other"))
    for time in ("6–8pm", "12.30 – 2:30 pm", "11am"):
        invoke(0, "show", "la-traviata", detail=DETAIL.replace("7:30pm", time))
    for time in ("99:99pm", "7:75am", "–pm", ""):
        data = invoke(0, "show", "la-traviata", detail=DETAIL.replace("7:30pm", time))
        assert [r["date"] for r in data["results"]] == ["2027-06-06"]
        assert "Skipped 1" in data["meta"]["warning"] and "2 & 4 June" in data["meta"]["warning"]
        invoke(6, "show", "la-traviata", detail=DETAIL.replace("7:30pm", time).replace("2:30pm", time))
    invoke(2, "show", "missing")
    invoke(2, "list", "--page", "2")
    invoke(6, "list", index='<a href="?page=2" rel = "nofollow next">More</a>' + INDEX)
    for bad in ("", INDEX[:-12], INDEX.replace("card-date", "card"), '<a rel="next">' + INDEX):
        invoke(6, "list", index=bad)
    missing_venue = DETAIL.replace(
        '<p class="opera_sidebar_title">Kiri Te Kanawa Theatre</p>'
        '<p class="opera_sidebar_details">Tāmaki Makaurau Auckland</p>', "")
    data = invoke(0, "show", "la-traviata", detail=DETAIL.replace("6 June 2027", "Saturday 11 July"))
    assert len(data["results"]) == 2 and "Saturday 11 July" in data["meta"]["warning"]
    data = invoke(0, "show", "la-traviata", detail=DETAIL.replace("2 &amp; 4", "31 &amp; 4"))
    assert [r["date"] for r in data["results"]] == ["2027-06-04", "2027-06-06"]
    assert "Skipped 1" in data["meta"]["warning"] and "31 June" in data["meta"]["warning"]
    mixed = DETAIL.replace("2 &amp; 4", "Wednesday 2 &amp; 4")
    data = invoke(0, "show", "la-traviata", detail=mixed)
    assert [r["date"] for r in data["results"]] == ["2027-06-02", "2027-06-06"]
    assert "Skipped 1" in data["meta"]["warning"] and "4 June" in data["meta"]["warning"]
    for bad in ("", missing_venue, DETAIL.replace("_city", "_other"),
                DETAIL.replace("divider", "changed"), DETAIL.replace("June", "JuneX")):
        invoke(6, "show", "la-traviata", detail=bad)
    invoke(4, "list", index=cli.nzfetch.Blocked("403"))
    invoke(5, "list", index=cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, "show", "la-traviata", detail=cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] shared labels, past dates, index conflicts, weekdays, changed pages and failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
