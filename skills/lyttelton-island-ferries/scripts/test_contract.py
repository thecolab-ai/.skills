#!/usr/bin/env python3
"""Offline ferry schedule and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import NOW, PAGES, fixtures
from contract_test import audit_skill


def query(key, page, code=0, now=NOW):
    with patch.object(cli, "fetch_text", side_effect=[page]):
        data = cli.lookup([key, "--json"], now)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == []
    return data


def check():
    fixtures()
    q, r = PAGES["quail"], PAGES["ripapa"]
    meta = query("Quail", q)["meta"]
    assert meta["currency"] == "NZD" and meta["fare_count"] == 4 and meta["paging_complete"]
    assert meta["latest_data"].startswith("2026-12-07") and meta["time_zone"] == "Pacific/Auckland"
    query("unknown", None, 2)
    query("quail", r, 6)
    query("quail", '<a href="?p=2" rel="nofollow NEXT">More</a>' + q, 6)
    query("quail", '<a href="?page=2">Next</a>' + q, 6)
    for page in ("", q[:-12], q + '<a rel = "next">', q.replace("Family Return", "Under 5"),
                 q.replace("Overnight Stays", "Other"),
                 q.replace("2026-12", "2027-01"), q.replace("Schedule subject", "Subject")):
        query("quail", page, 6)
    for page in (r.replace("Operating Dates", "Dates"), r.replace("return times", "times")):
        query("ripapa", page, 6)
    query("ripapa", r, now=datetime(2027, 3, 14, 10, 59, tzinfo=timezone.utc))
    past = query("ripapa", r, now=datetime(2027, 3, 14, 11, tzinfo=timezone.utc))
    assert "have passed" in past["meta"]["warning"]
    assert "366 days" in query("quail", q.replace("2026-12", "2024-12"))["meta"]["warning"]
    query("ripapa", cli.nzfetch.Blocked("403"), 4)
    query("quail", cli.nzfetch.FetchError("timeout"), 5)
    limited = query("quail", cli.nzfetch.RateLimited("429", retry_after="50"), 4)
    assert limited["error"]["retry_after"] == "50"


def check_answers():
    q, r = PAGES["quail"], PAGES["ripapa"]
    q = q.replace("Ōtamahua", "Otamahua").replace("&#8211;", "—")
    q = q.replace("</html>", "<h2>Tour Highlights</h2><p>A 15-minute ferry crossing from Lyttelton.</p></html>")
    for key in ("Quail Island", "“Ōtamahua”", "Otamahua", "Quail–Island", "Quail Island (Ōtamahua)"):
        row, = query(key, q)["results"]
        assert row["crossing_minutes"] == 15 and len(row["fares"]) == 4
    r = r.replace("</html>", """
        <li><strong>Trip Duration:</strong> Two hours ashore.</li>
        <h3>Where do the Black Cat Lyttelton services depart from?</h3>
        <div class="rank-math-answer "><p>From B Jetty.</p></div>
        <h3>Is there parking available at the Lyttelton wharf?</h3>
        <div class="rank-math-answer "><p>No parking on the wharf.</p></div></html>""")
    result = query("Rīpapa Island", r)
    row, = result["results"]
    assert row["departure_faq"] == "From B Jetty." and row["parking_faq"] == "No parking on the wharf."
    assert row["duration_note"] == "Two hours ashore." and "11.15am" in row["trip_faq"]
    assert "different trip lengths" in result["meta"]["warning"]
    future = query("ripapa", r.replace("Sunday 6 December 2026, ", ""))
    assert "past trips" not in future["meta"]["warning"]

    bad = q.replace("$45", "").replace("10:15 am", "TBC")
    assert query("quail", q.replace("Family Return", "Couple"))["meta"]["skipped"] == ["Fare Couple — $110"]
    result = query("quail", bad)
    assert result["meta"]["fare_count"] == 3 and result["meta"]["skipped_count"] == 2
    assert "Adult" in result["meta"]["skipped"][0] and "Lyttelton" in result["meta"]["skipped"][1]
    assert len(result["results"][0]["sailings"]) == 2
    with patch.object(cli, "fetch_text", return_value=bad), redirect_stdout(io.StringIO()) as output:
        assert cli.main(["quail"]) == 0
    assert "Skipped | 2 | Fare Adult" in output.getvalue() and "Ferry crossing (minutes) 15" in output.getvalue()
    result = query("ripapa", r.replace("Sunday 6", "Tuesday 6"))
    assert result["meta"]["skipped"] == ["Operating date Tuesday 6 December 2026"]
    assert len(result["results"][0]["operating_dates"]) == 3 and "Tuesday" not in result["results"][0]["sailings"][0]
    result = query("ripapa", r.replace("Sunday 10", "Friday 10"))
    assert result["meta"]["skipped_count"] == 2 and "2:00 pm" not in result["results"][0]["sailings"][1]
    result = query("ripapa", r.replace("10 January", "17 January", 1))
    assert result["meta"]["skipped_count"] == 1 and "2:00 pm" not in result["results"][0]["sailings"][1]
    query("quail", q.replace("—", "?"), 6)
    query("quail", q.replace("10:15 am", "TBC").replace("3:30 pm", "TBC").replace("3:15 pm", "TBC"), 6)
    query("quail", "<!--" + q + "--></html>", 6)


def check_damaged_sailings():
    q, r = PAGES["quail"], PAGES["ripapa"]
    query("quail", q.replace("Family Return", "Adult (18+)"), 6)
    normal = query("O\u0304tamahua", q.replace("10:15 am", "from 10:15 am"))
    assert normal["meta"]["skipped_count"] == 0
    simple = q.replace("Adult (16+)", "Adult").replace("Child (5-15)", "Child")
    assert query("quail", simple)["meta"]["fare_count"] == 4
    alternate = q.replace("daily year-round", "on weekends and holidays")
    assert len(query("quail", alternate)["results"][0]["sailings"]) == 3
    for bad in ("3:80 pm", "TBC"):
        data = query("quail", q.replace("3:40 pm", bad))
        assert data["meta"]["skipped_count"] == 1
        assert all(bad not in line for line in data["results"][0]["sailings"])
        for key, page, time, index, regular in (("quail", q, "12:15 pm", 0, "10:15 am"),
                                                ("ripapa", r, "2:00 pm", 1, "11:30 am")):
            data = query(key, page.replace(time, bad))
            line = data["results"][0]["sailings"][index]
            assert regular in line and bad not in line
            assert data["meta"]["skipped_count"] == 1 and bad in data["meta"]["skipped"][0]
    query("ripapa", r.replace("9:00 am", "TBC").replace("11:30 am", "TBC"), 6)


def check_redirects():
    url = cli.BASE + cli.PATHS["quail"]
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = b"sample", "text/plain", canonical
        assert cli.fetch_text(url) == "sample"
        for wrong in (url + "/other", url + "?page=2"):
            fetch.return_value = b"sample", "text/plain", wrong
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    check()
    check_answers()
    check_damaged_sailings()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
