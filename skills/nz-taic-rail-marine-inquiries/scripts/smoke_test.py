#!/usr/bin/env python3
"""Saved register records and one page first, then one bounded live question."""
import json

from harness import ask, check_envelope, check_failures, cli, live, load

FEED = "/inquiries-recommendations-map?"
RECORDS, PAGE = json.loads(load("register.json")), load("mo-2024-205.html")


def feed(records=RECORDS, size=5):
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
    interim, final = RECORDS[2], RECORDS[4]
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

    seen = []
    code, data = ask("search", replies=feed(), seen=seen)
    check_envelope(code, data)
    code_odd, odd_page = ask("search", replies=feed([None, {"path": [{}]}, *RECORDS[:2]]))
    assert code_odd == 0 and odd_page["meta"]["skipped_count"] == 2 and len(odd_page["results"]) == 2
    wrong_point = {**RECORDS[0], "field_incident_location": [{"lat": "NaN", "lng": 185}]}
    code_map, mapped = ask("search", "--format", "geojson", replies=feed([wrong_point, *RECORDS[1:]]))
    assert code_map == 0 and all(f["id"] != cli.taic.label(wrong_point) for f in mapped["features"])
    rows = {r["number"]: r for r in data["results"]}
    assert data["meta"]["count"] == 8 and not data["meta"]["more_available"] and "field_mode%5B262%5D=262&field_mode%5B261%5D=261" in seen[0]
    assert {r["mode"] for r in data["results"]} == {"rail", "maritime"} and data["meta"]["latest_data"] == "2026-12-21T23:02+13:00"
    # The final report can be out while the register still says "in progress".
    late = rows["MO-2024-205"]
    assert late["inquiry_status"] == "in-progress" and late["outcome"] == "report published, register still says in progress"
    assert late["published_date"] == "2026-12-18" and late["report_pdf"].endswith("Final%20Report.pdf") and late["interim_report_pdf"] is None
    # An interim report filed where a final one goes is still interim, dated or not.
    for number, when in (("RO-2026-105", "2026-10-15"), ("MO-2026-201", None)):
        row = rows[number]
        assert (row["outcome"], row["published_date"], row["report_pdf"], row["interim_report_date"]) == ("in progress", None, None, when)
        assert "Interim" in row["interim_report_pdf"]
    assert rows["MO-2011-201"]["outcome"] == "finished, only an interim report file is listed"
    assert rows["RO-1996-111"]["outcome"] == "discontinued, no report published"

    code, data = ask("search", "--mode", "rail", replies=feed([r for r in RECORDS if r["field_mode"][0]["target_id"] == 262]), seen=seen)
    assert {r["mode"] for r in data["results"]} == {"rail"} and "261" not in seen[-1]
    code, data = ask("search", "Otira", "derailment", replies=feed())
    assert [r["number"] for r in data["results"]] == ["RO-2026-109"] and data["meta"]["report_text_only"] == 7
    code, data = ask("search", "--published-from", "2026-11-01", replies=feed(RECORDS[4:5] + RECORDS[3:4]))
    assert [r["number"] for r in data["results"]] == ["MO-2024-205"]

    code, data = ask("search", "--bbox", "172,-44,173.5,-43", replies=feed())  # Christchurch and Banks Peninsula
    assert "MO-2026-204" in {r["number"] for r in data["results"]} and "RO-2026-109" not in {r["number"] for r in data["results"]}
    code, data = ask("search", "--bbox", "172,-44,173.5,-43", "--format", "geojson", replies=feed())
    assert data["type"] == "FeatureCollection" and data["features"][0]["geometry"]["type"] == "Point" and "count" in data["meta"]
    nowhere = [{**r, "field_incident_location": []} for r in RECORDS]
    code, data = ask("search", "--bbox", "172,-44,173.5,-43", replies=feed(nowhere))
    assert code == 0 and data["results"] == [] and data["meta"]["without_map_point"] == 8 and "no map point" in data["meta"]["warnings"][0]
    code, data = ask("search", "submarine", replies={FEED: b"[]"})
    check_envelope(code, data)
    assert code == 0 and data["results"] == []

    odd = {**RECORDS[1], "field_incident_location": [{"lat": "north", "lng": 1}]}
    code, data = ask("search", replies=feed([RECORDS[0], odd] + RECORDS[2:]))
    assert code == 0 and data["meta"]["partial"] and data["meta"]["count"] == 7 and data["meta"]["skipped"][0].startswith("RO-2026-109")
    code, data = ask("search", replies={**feed(), "&page=1": cli.nzfetch.FetchError("timed out")})
    assert code == 5

    code, data = ask("inquiry", "mo-2024-205", replies={**feed(), "/inquiry/mo-2024-205": PAGE})
    check_envelope(code, data)
    row, = data["results"]
    assert row["sections"][0]["heading"] == "Executive summary" and len(row["recommendations"]) == 3 and not data["meta"]["warnings"]
    for bad in (["inquiry", "AO-2024-007"], ["inquiry", "RO-2026-999"], ["search", "--mode", "road"], ["search", "--bbox", "173,-44,172,-43"],
                ["inquiry", "MO-2024-205", "--section", "weather"], ["search", "--to", "today"]):
        code, data = ask(*bad, replies={**feed(), "/inquiry/mo-2024-205": PAGE})
        assert code == 2, (bad, data)
        check_envelope(code, data)
    check_failures(["search"], FEED)
    check_failures(["inquiry", "MO-2024-205"], "/inquiry/mo-2024-205", feed())


def main():
    check_fixture()
    print("[PASS] fixture: outcomes, interim and late reports, modes, places, paging and failures")

    def check(data):
        assert "RO-2026-109" in {r["number"] for r in data["results"]} and all(r["mode"] == "rail" for r in data["results"])

    return live("rail events in late 2026", ["search", "--mode", "rail", "--from", "2026-09-01", "--to", "2026-12-29"], check)


if __name__ == "__main__":
    raise SystemExit(main())
