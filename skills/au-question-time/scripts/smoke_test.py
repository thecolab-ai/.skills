"""Check the live Hansard question blocks once."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture blocks, interjections and search")
    data = cli.run(["house", "2026-11-25", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network error", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = data["meta"]
    assert meta["paging_complete"] and meta["returned"] + meta["skipped_count"] == meta["total_blocks"]
    assert all(r["topic"] and r["paragraphs"] for r in data["results"])
    print("[PASS] live listing", meta["returned"], "blocks,", meta["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
