#!/usr/bin/env python3
"""One fixture check and two bounded live checks."""
import testkit
import test_contract


def main() -> int:
    test_contract.budget_periods()
    print("[PASS] fixture: three budget periods are read from the trimmed workbook")
    failed = 0
    for arguments, sound in ((("budgets",), lambda rows: len(rows) >= 3 and rows[0]["emissions_budget"] == 72.5),
                             (("quarterly", "--last", "4"), lambda rows: len(rows) >= 4 and all(len(row["values"]) == 4 for row in rows))):
        state, answer = testkit.live(*arguments)
        if state != "ok":
            print(f"[{state.upper()}] live {arguments[0]}: {answer['message']}")
            failed += state == "fail"
        elif answer["meta"]["partial"] or not sound(answer["results"]):
            print(f"[FAIL] live {arguments[0]}: unexpected answer {answer['results'][:2]}")
            failed += 1
        else:
            print(f"[PASS] live {arguments[0]}: {len(answer['results'])} records, latest data {answer['meta']['latest_data']}")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
