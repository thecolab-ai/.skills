"""One live gazette read."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture totals and filters")
    data = cli.run(["--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network error", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    m = data["meta"]
    assert m["paging_complete"] and len(data["results"]) == m["readable_divisions"] > 0
    assert all(r["state"] in cli.STATES and r["division"] for r in data["results"])
    print("[PASS]", m["latest_data"], m["matches"], "divisions, partial", m["partial"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
