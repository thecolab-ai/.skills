#!/usr/bin/env python3
"""One fixture check and one bounded live check."""
import testkit
import test_contract


def main() -> int:
    test_contract.newest_year()
    print("[PASS] fixture: the newest measured year is read from the trimmed workbook")
    state, answer = testkit.live("removals", "--from", "2020")
    if state != "ok":
        print(f"[{state.upper()}] live removals: {answer['message']}")
        return int(state == "fail")
    newest = {row["flow"]: row["value"] for row in answer["results"] if str(row["year"]) == answer["meta"]["latest_data"]}
    if answer["meta"]["partial"] or not newest.get("net", 0) < 0 or not newest.get("deforestation", 0) > 0 or answer["meta"]["latest_data"] < "2024":
        print(f"[FAIL] live removals: unexpected figures {newest}")
        return 1
    print(f"[PASS] live: {answer['meta']['latest_data']} net {newest['net']}, deforestation {newest['deforestation']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
