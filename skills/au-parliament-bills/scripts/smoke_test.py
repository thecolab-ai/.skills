"""Check the live parliamentary bills listing once."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture bills, sponsors, search and paging")
    data = cli.run(["--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network error", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = data["meta"]
    assert meta["paging_complete"] and meta["matches"] + meta["skipped_count"] == meta["total_listed"]
    assert all(r["title"] and r["url"].startswith(cli.ROOT + "/") for r in data["results"])
    print("[PASS] live listing", meta["matches"], "bills,", meta["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
