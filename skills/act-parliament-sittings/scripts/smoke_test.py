"""Check the live ACT sitting calendar once."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture rows, search, overlaps and inclusive dates")
    data = cli.run(["--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network error", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = data["meta"]
    assert meta["paging_complete"] and meta["returned"] + meta["skipped_count"] == meta["total"]
    assert all(r["summary"] and r["start"] <= r["end"] for r in data["results"])
    print("[PASS] live listing", meta["returned"], "rows,", meta["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
