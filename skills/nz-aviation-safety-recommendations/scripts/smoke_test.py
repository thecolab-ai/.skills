#!/usr/bin/env python3
"""Saved register records and one page first, then one bounded live question."""
import json

from harness import ask, check_envelope, check_failures, cli, live, load

FEED, FORM = "/inquiries-recommendations-map?", "/inquiries-recommendations?"
RECORDS, PAGE = json.loads(load("register.json")), load("02926.html")


def feed(records=RECORDS, size=5):
    """The register in pages, then the empty list that ends it. Page 1 has no page number in its address."""
    pages = [records[i:i + size] for i in range(0, len(records), size)] + [[]]
    return {FORM: load("form.html"), **{(f"&page={n}" if n else FEED): json.dumps(p).encode() for n, p in enumerate(pages)}}


def check_fixture():
    code, data = ask("list", replies=feed())
    check_envelope(code, data)
    code_odd, odd_page = ask("list", replies=feed([None, {"path": [{}]}, *RECORDS[:2]]))
    assert code_odd == 0 and odd_page["meta"]["skipped_count"] == 2 and len(odd_page["results"]) == 2
    rows = {r["number"]: r for r in data["results"]}
    # TAIC holds 003/25 twice. It is one recommendation.
    assert len(RECORDS) == 10 and data["meta"]["count"] == 9 == len(rows) and data["meta"]["latest_data"] == "2026-11-25"
    assert rows["029/26"]["recipient"] == "CAA" and rows["029/26"]["inquiries"][0]["number"] == "AO-2023-007"
    assert rows["007/17"]["recipient"] == "FAA"  # missing from the site's list of names
    assert rows["015/16"]["inquiries"] == []  # its inquiry has no address in the register
    assert rows["no ID114"]["url"].endswith("/recommendation/no-id114")
    assert "accepted or carried out" in data["meta"]["scope"]
    assert any("019/13" in w and "full text" in w for w in data["meta"]["warnings"])

    seen = []
    code, data = ask("list", "--recipient", "FAA", seen=seen, replies={**feed(), "field_recipient_name=430": b"[]"})
    assert code == 0 and [r["number"] for r in data["results"]] == ["007/17"]
    assert not data["meta"]["partial"] and all("field_recipient_name=" not in u for u in [*seen, data["meta"]["source_url"]])

    seen = []
    code, data = ask("list", "--recipient", "Airbus", replies=feed())
    assert code == 0 and [r["number"] for r in data["results"]] == ["037/26"]
    assert ask("list", "--recipient", "", replies=feed())[0] == 2
    empty = {f"field_recipient_name={n}": b"[]" for n in (264, 601)}
    code, data = ask("list", "--recipient", "Civil Aviation Authority", seen=seen, replies={**feed(), **empty})
    check_envelope(code, data)
    assert code == 0 and data["results"] == [] and data["meta"]["recipients_matched"] == ["CAA", "MOT & CAA"]
    assert sum("field_recipient_name=" in u for u in seen) == 2
    caa, joint = ([r for r in RECORDS if r["field_recipient_name"][0]["target_id"] == n] for n in (264, 601))
    both = {**feed(), **{f"field_recipient_name={n}{page}": body for n, records in ((264, caa), (601, joint))
                         for page, body in (("", json.dumps(records).encode()), ("&page=1", b"[]"))}}
    code, data = ask("list", "--recipient", "CAA", "--limit", "2", replies=both)
    assert [(r["number"], r["recipient"]) for r in data["results"]] == [("029/26", "CAA"), ("042/25", "MOT & CAA")] and data["meta"]["more_available"]

    code, data = ask("list", "--from", "2025-03-01", "--to", "2026-10-01", replies=feed())
    assert [r["number"] for r in data["results"]] == ["029/26", "042/25"]
    code, data = ask("list", "fire", "switch", seen=seen, replies=feed())
    assert [r["number"] for r in data["results"]] == ["036/26", "037/26"] and data["meta"]["matched_elsewhere"] == 7
    assert "search_api_fulltext=fire+switch" in seen[-1] and any("whole words" in w for w in data["meta"]["warnings"])

    odd = {**RECORDS[0], "field_published_date": []}
    code, data = ask("list", replies=feed([odd] + RECORDS[1:]))
    assert code == 0 and data["meta"]["partial"] and data["meta"]["count"] == 8 and data["meta"]["skipped"][0].startswith("036/26")
    code, data = ask("list", replies=feed([odd]))
    assert code == 6
    code, data = ask("list", replies={**feed(), "&page=1": cli.nzfetch.Blocked("challenge")})
    assert code == 4

    for typed in ("029/26", "02926"):
        code, data = ask("recommendation", typed, replies={"/recommendation/02926": PAGE})
        check_envelope(code, data)
        row, = data["results"]
        assert (row["number"], row["recipient"], row["issued"]) == ("029/26", "CAA", "2026-08-27") and "CVR recording" in row["wording"]
        assert row["inquiries"][0]["title"].startswith("De Havilland")
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    rail = PAGE.replace(b'data-mode="aviation"', b'data-mode="rail"')
    for bad, page in ((["recommendation", "29/26"], PAGE), (["recommendation", "029/26"], missing), (["recommendation", "029/26"], rail),
                      (["list", "--recipient", "Whanganui"], PAGE), (["list", "--recipient", "NZ"], PAGE), (["list", "--recipient", " "], PAGE),
                      (["list", "--from", "2026-13-01"], PAGE), (["list", "--from", "2026-02-01", "--to", "2026-01-01"], PAGE),
                      (["list", "--limit", "0"], PAGE), (["list", "?"], PAGE)):
        code, data = ask(*bad, replies={**feed(), "/recommendation/02926": page})
        assert code == 2, (bad, data)
        check_envelope(code, data)
    for page in (PAGE.replace(b"029/26", b"030/26"), PAGE.replace(b"field--name-field-rich-content", b"field--other"), PAGE[:-40]):
        code, data = ask("recommendation", "029/26", replies={"/recommendation/02926": page})
        assert code == 6, data
    check_failures(["list"], FEED, feed())
    check_failures(["list"], FORM, feed())
    check_failures(["recommendation", "029/26"], "/recommendation/02926")


def main():
    check_fixture()
    print("[PASS] fixture: duplicates, recipients, dates, words, long wording, paging and failures")

    def check(data):
        assert all(r["recipient"] in ("CAA", "MOT & CAA") for r in data["results"]) and "046/25" in {r["number"] for r in data["results"]}

    return live("CAA recommendations in late 2025", ["list", "--recipient", "CAA", "--from", "2025-07-01", "--limit", "60"], check)


if __name__ == "__main__":
    raise SystemExit(main())
