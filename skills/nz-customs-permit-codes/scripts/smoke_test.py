#!/usr/bin/env python3
"""Fixture checks for both Customs pages, then bounded live checks."""

from harness import call, failures, fixture, live, nzfetch, offline, text

IMPORT, EXPORT = fixture("import.html"), fixture("export.html")


def pages(imports=IMPORT, exports=EXPORT):
    return {"permits-to-import-alerts": imports, "clear-prohibited-and-restricted": exports}


def named(data, topic):
    return next(r for r in data["results"] if r["topic"] == topic)


def fields(record):
    return {c["code"]: c["field"] for c in record["codes"]}


def check_offline():
    with offline(pages()):
        note = call("search", "pounamu")[1]["meta"]["note"]
        assert "No topic" not in note and "leaves out" in note
    with offline(pages(exports=EXPORT.replace(b"</main>", b'<a href="?page=2" rel="next">Next</a></main>'))):
        assert call("topics", "--direction", "export")[0] == 6
    with offline(pages()):
        code, data = call("topics")
        goods = [(r["direction"], r["topic"]) for r in data["results"] if r["kind"] == "goods"]
        assert code == 0 and len(goods) == len(set(goods)) == 30 + 18 and not data["meta"]["partial"]
        assert [o["topic"] for o in data["meta"]["omitted"]] == ["Pounamu (greenstone)", "Protected New Zealand objects"]
        assert not any("other_wording" in r for r in data["results"])
        assert fields(named(data, "Agricultural items - used items")) == {"NEW": "Prohibited", "MUD": "Prohibited goods"}
        assert fields(named(data, "Animals and animal products")) == {"MEL": "Permit number", "APA": "Permit number", "MSN": "Other information", "EMP": "Other information"}
        assert fields(named(data, "Dairy products")) == {"APD": "Permit number", "DPN": "Prohibited", "DPQ": "Prohibited"}
        assert fields(named(data, "Horticultural products")) == {"HOE": "Permit number", "ZIL": "Permit number"}
        assert fields(named(data, "Ozone-depleting substances"))["NOZ"] is None
        assert named(data, "Libya")["group"] == "United Nations sanctions" and "group" not in named(data, "Trout and trout products")
        assert named(data, "Trout and trout products")["text"][-1] == "You must give us a copy of the approval."
        assert len(named(data, "United Nations sanctions")["covers"]) == 6
        code, data = call("search", "kiwifruit")
        assert code == 0 and [r["topic"] for r in data["results"]] == ["Horticultural products"]
        assert data["meta"]["latest_data"] == "2025-08-13T10:00+12:00" and data["meta"]["source_url"].endswith("for-export")
        data = call("search", "Rough Diamonds")[1]
        assert [r["direction"] for r in data["results"]] == ["import", "export"]
        data = call("code", "mud", "--direction", "import")[1]
        assert data["results"][0]["codes"][0]["field"] == "Prohibited goods" and data["meta"]["latest_data"].startswith("2023-11-20")
        for words in (("search", "greenstone"), ("code", "ANT")):
            code, data = call(*words)
            assert code == 0 and not data["results"] and data["meta"]["omitted"] and "leaves out" in data["meta"]["note"]
        code, data = call("search", "unicorns")
        assert code == 0 and data["results"] == [] and "does not mean" in data["meta"]["note"]
        assert "more than two years ago" in text("search", "wine") and "WIF (field not named)" in text("search", "wine")
        for bad in (("search", "--", "ox"), ("search", "--", " - "), ("code", "MUDDY"), ("search", "wine", "--direction", "transit")):
            assert call(*bad)[0] == 2, bad
    # The two printings of a topic differ: both are shown.
    with offline(pages(IMPORT.replace(b"to import explosives", b"to bring in explosives", 1))):
        topic = named(call("search", "explosives")[1], "Explosives")
        assert len(topic["other_wording"]) == 1
    # One page fails, or one topic is empty: the rest is returned and marked partial.
    with offline(pages(exports=nzfetch.FetchError("down"))):
        code, data = call("search", "diamonds")
        assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 1 and "whole export page" in data["meta"]["skipped"][0]
        assert call("search", "diamonds", "--direction", "export")[0] == 5
    with offline(pages(exports=EXPORT.replace(b"</main>", b"<details><summary>Moon dust</summary></details></main>"))):
        data = call("search", "wine")[1]
        assert data["meta"]["partial"] and "Moon dust" in data["meta"]["skipped"][0] and data["results"]
    for broken in (EXPORT[: len(EXPORT) // 2], EXPORT.replace(b"Page updated", b"Seen"), EXPORT.replace(b"summary", b"b")):
        with offline(pages(exports=broken)):
            assert call("topics", "--direction", "export")[0] == 6
    failures("search", "wine")


def main():
    check_offline()
    print("[PASS] fixtures: topics once each, codes and fields, omissions, partial answers and failures")
    def import_page(data):
        assert "MUD" in fields(named(data, "Agricultural items - used items"))

    def export_page(data):
        assert fields(named(data, "Horticultural products"))["ZIL"] == "Permit number"
    return live([("import code", ("code", "MUD", "--direction", "import"), import_page),
                 ("export goods", ("search", "kiwifruit", "--direction", "export"), export_page)])


if __name__ == "__main__":
    raise SystemExit(main())
