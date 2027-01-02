#!/usr/bin/env python3
"""Saved register records and pages first, then one bounded live question."""
import json

from harness import ask, check_envelope, check_failures, cli, live, load

FEED = "/inquiries-recommendations-map?"
RECORDS = json.loads(load("register.json"))
OPEN, FINAL = load("ao-2026-011.html"), load("ao-2024-007.html")


def feed(records=RECORDS, size=4):
    """The register in pages, then the empty list that ends it. Page 1 has no page number in its address."""
    pages = [records[i:i + size] for i in range(0, len(records), size)] + [[]]
    return {(f"&page={n}" if n else FEED): json.dumps(p).encode() for n, p in enumerate(pages)}


def check_macrons():
    # One shared hit, then different second pages. Each search ends independently.
    marked, plain = "search_api_fulltext=Kaik%C5%8Dura", "search_api_fulltext=Kaikoura"
    first, second, third, fourth = RECORDS[:4]
    replies = {
        marked: json.dumps([second]).encode(), marked + "&page=1": json.dumps([third]).encode(),
        plain: json.dumps([first, second]).encode(), plain + "&page=1": json.dumps([fourth]).encode(),
        "&page=2": b"[]",
    }
    expected = [cli.taic.label(r) for r in RECORDS[:4]]
    for limit in (2, 3, 4):
        code, data = ask("search", "Kaikōura", "--full-text", "--limit", str(limit), replies=replies)
        assert code == 0 and [r["number"] for r in data["results"]] == expected[:limit]
        meta = data["meta"]
        assert meta["count"] == limit and meta["more_available"] == (limit < 4) and not meta["partial"]

    code, data = ask("search", "Kaikōura", replies=replies)
    assert code == 0 and not data["results"] and data["meta"]["report_text_only"] == 4
    damaged = json.dumps([{**third, "field_status": []}]).encode()
    for other in (b"[]", damaged):
        code, data = ask("search", "Kaikōura", "--full-text",
                         replies={**replies, marked + "&page=1": damaged, plain + "&page=1": other})
        assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1

    # The older incident has a newer final report than the other inquiry’s interim report.
    interim, final = RECORDS[1], RECORDS[3]
    code, data = ask("search", "Kaikōura", "--full-text", "--sort", "latest-report",
                     replies={marked: json.dumps([interim]).encode(), plain: json.dumps([final]).encode(),
                              "&page=1": b"[]"})
    assert code == 0 and [r["number"] for r in data["results"]] == [cli.taic.label(final), cli.taic.label(interim)]

    seen = []
    code, data = ask("search", "Kaikoura", replies={FEED: b"[]"}, seen=seen)
    assert code == 0 and len(seen) == 1 and plain in seen[0]
    for failed in (marked, plain):
        code, data = ask("search", "Kaikōura", "--full-text",
                         replies={**replies, failed + "&page=1": cli.nzfetch.FetchError("timed out")})
        assert code == 5 and not data["results"]


def check_fixture():
    check_macrons()

    code, data = ask("search", replies=feed())
    check_envelope(code, data)
    code_odd, odd_page = ask("search", replies=feed([None, {"path": [{}]}, *RECORDS[:2]]))
    assert code_odd == 0 and odd_page["meta"]["skipped_count"] == 2 and len(odd_page["results"]) == 2
    wrong_point = {**RECORDS[0], "field_incident_location": [{"lat": "NaN", "lng": 185}]}
    code_map, mapped = ask("search", "--format", "geojson", replies=feed([wrong_point, *RECORDS[1:]]))
    assert code_map == 0 and all(f["id"] != cli.taic.label(wrong_point) for f in mapped["features"])
    rows = {r["number"]: r for r in data["results"]}
    assert data["meta"]["count"] == 7 and not data["meta"]["more_available"] and not data["meta"]["partial"]
    assert (rows["AO-2024-007"]["outcome"], rows["AO-2024-007"]["published_date"], rows["AO-2024-007"]["interim_report_date"]) == (
        "report published", "2026-12-10", "2025-12-04")
    # An interim report on an open inquiry is not the final one, whatever the register calls it.
    early = rows["AO-2026-002"]
    assert early["outcome"] == "in progress" and early["published_date"] is None and early["interim_report_date"] == "2026-09-10"
    assert early["report_pdf"] is None and "Interim" in early["interim_report_pdf"]
    # "Published" can mean dropped without a report.
    assert rows["AO-2007-007"]["inquiry_status"] == "published" and rows["AO-2007-007"]["outcome"] == "discontinued, no report published"
    assert "AO-2025-011" in rows and "AO-1990-013T" in rows and rows["AO-2026-011"]["stage"] == "Inquiry open"
    assert data["meta"]["latest_data"] == "2026-12-16T12:04+13:00"

    # Repeats across pages are listed once, and the filters reach the register.
    seen = []
    code, data = ask("search", "Whanganui", "runway", "--status", "in-progress", "--from", "2026-01-01", seen=seen,
                     replies=feed(RECORDS[:4] + RECORDS[3:5]))
    assert [r["number"] for r in data["results"]] == ["AO-2026-011"] and data["results"][0]["matched_in"] == "title"
    assert "search_api_fulltext=Whanganui+runway" in seen[0] and "field_status%5B259%5D=259" in seen[0] and "min%5D=2026-01-01" in seen[0]
    code, data = ask("search", "Whanganui", replies=feed())
    assert data["meta"]["count"] == 1 and data["meta"]["report_text_only"] == 6 and "--full-text" in data["meta"]["warnings"][0]
    code, data = ask("search", "Whanganui", "--full-text", replies=feed())
    assert data["meta"]["count"] == 7 and data["results"][1]["matched_in"] == "report text"

    # Report dates are checked here because the register ignores that filter.
    code, data = ask("search", "--published-from", "2025-07-01", "--published-to", "2026-11-30", replies=feed(RECORDS[3:4] + RECORDS[1:2] + RECORDS[4:]))
    assert [r["number"] for r in data["results"]] == ["AO-2026-002"]
    code, data = ask("search", "--limit", "2", replies=feed())
    assert data["meta"]["count"] == 2 and data["meta"]["more_available"] and "More records" in data["meta"]["warnings"][0]

    code, data = ask("search", "--bbox", "174,-41,176,-39", "--format", "geojson", replies=feed())
    assert code == 0 and data["type"] == "FeatureCollection" and [f["id"] for f in data["features"]] == ["AO-2026-011"]
    assert data["features"][0]["geometry"]["coordinates"][0] > 170 and data["meta"]["without_map_point"] >= 1

    code, data = ask("search", "zeppelin", replies={FEED: b"[]"})
    check_envelope(code, data)
    assert code == 0 and data["results"] == [] and data["meta"]["count"] == 0

    # One odd record is named and left out. A register of nothing but odd records is an error.
    odd = {**RECORDS[0], "field_status": [{"target_id": 999}], "path": [{"alias": "/inquiry/ao-2026-012"}]}
    code, data = ask("search", replies=feed([odd] + RECORDS[1:]))
    assert code == 0 and data["meta"]["partial"] and data["meta"]["count"] == 6 and "AO-2026-011" in data["meta"]["skipped"][0]
    code, data = ask("search", replies=feed([odd]))
    assert code == 6
    code, data = ask("search", replies={FEED: json.dumps(RECORDS).encode()})  # the same page for ever
    assert code == 6 and "repeats" in data["error"]["message"]
    code, data = ask("search", replies={**feed(), "&page=1": cli.nzfetch.FetchError("timed out")})
    assert code == 5

    code, data = ask("inquiry", "ao 2024 007", replies={**feed(), "/inquiry/ao-2024-007": FINAL})
    check_envelope(code, data)
    row, = data["results"]
    assert row["sections"][0]["heading"] == "Executive summary" and "At 1551 on Sunday 1 December 2024" in row["sections"][0]["text"]
    assert [r["number"] for r in row["recommendations"]] == ["036/26", "037/26", "045/25"]
    code, data = ask("inquiry", "AO-2024-007", "--section", "findings", replies={**feed(), "/inquiry/ao-2024-007": FINAL})
    assert [p["heading"] for p in data["results"][0]["sections"]] == ["Findings"]
    code, data = ask("inquiry", "AO-2026-011", replies={**feed(), "/inquiry/ao-2026-011": OPEN})
    assert data["results"][0]["outcome"] == "in progress" and "still in progress" in data["meta"]["warnings"][0]

    for bad in (["inquiry", "RO-2024-101"], ["inquiry", "AO-2026-999"], ["inquiry", "AO-2024-007", "--section", "weather"], ["search", "--x"],
                ["search", "--from", "2026-13-01"], ["search", "--from", "2026-02-01", "--to", "2026-01-01"], ["search", "--status", "closed"],
                ["search", "--limit", "0"], ["search", "--sort", "incident", "--published-from", "2026-01-01"], ["search", "..."]):
        code, data = ask(*bad, replies={**feed(), "/inquiry/ao-2024-007": FINAL})
        assert code == 2, (bad, data)
        check_envelope(code, data)
    for page in (FINAL[:-30], FINAL.replace(b'data-status="published"', b'data-status="in-progress"'), OPEN):
        code, data = ask("inquiry", "AO-2024-007", replies={**feed(), "/inquiry/ao-2024-007": page})
        assert code == 6, data
    check_failures(["search"], FEED)
    check_failures(["inquiry", "AO-2024-007"], "/inquiry/ao-2024-007", feed())


def main():
    check_fixture()
    print("[PASS] fixture: outcomes, interim reports, text matches, dates, map points, paging and failures")

    def check(data):
        assert data["results"][0]["number"] == "AO-2026-011" and data["results"][0]["incident_date"] == "2026-11-27"

    return live("Whanganui runway incident", ["search", "Whanganui", "runway", "--from", "2026-11-01"], check)


if __name__ == "__main__":
    raise SystemExit(main())
