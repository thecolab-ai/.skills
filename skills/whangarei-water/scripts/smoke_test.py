#!/usr/bin/env python3
"""Check dam readings and complete restriction tables."""
from datetime import date
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"


def fixtures():
    dam = (ROOT / "dams.html").read_text()
    table = (ROOT / "table.html").read_text()
    rule = '<tr><th scope="row">Use {}</th><td>Yes</td><td>Yes</td><td>No</td><td>No</td></tr>'

    def section(counts):
        return "".join(table.format(number=i, rows="".join(rule.format(j) for j in range(count)))
                       for i, count in enumerate(counts))

    rules = (ROOT / "rules.html").read_text().format(
        home=section([4, 3, 3, 2]), business=section([2, 3, 4, 2, 2, 1, 1, 1]))
    return dam, rules


if __name__ == "__main__":
    dam, rules = fixtures()
    assert len(cli.dams(dam, date(2020, 7, 3))[0]) == 2
    assert len(cli.restrictions(rules)[0]) == 28
    print("[PASS] fixture")
    for mode, count in [("dams", 2), ("restrictions", 28)]:
        result = cli.lookup([mode])
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                break
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        assert count == len(result["results"]) == result["meta"]["total"]
        print("[PASS]", mode, count, result["meta"]["latest_data"])
