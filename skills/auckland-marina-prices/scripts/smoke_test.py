#!/usr/bin/env python3
"""Check marina table units and row counts."""
from pathlib import Path
import cli


def fixture(marina="gulf"):
    template = (Path(__file__).resolve().parents[1] / "tests/fixtures" / (marina + ".html")).read_text()
    if marina == "gulf":
        table = "<table><tr><th>Inclusive Vessel Length</th><th>Short term daily rate</th><th>Long term daily rate</th></tr>"
        for n in range(1, 9):
            table += f"<tr><td>{n} m ({n*3} ft)</td><td>$12</td><td>$10</td></tr>"
        table += "<tr><td>9m+ (27ft ft)</td><td>$2/metre/day</td><td>$1/metre/day</td></tr></table>"
        return template.format(table=table)
    long = "".join(f"{{start row}}{n} Cat | {n*3} | $40.00 | $1,200.00{{end row}}<br/>" for n in range(1, 24))
    nights = "".join(f"{{start row}}{n}m – {n+1}m | $50.00{{end row}}<br/>" for n in range(1, 5))
    return template.replace("LONG_ROWS", long).replace("NIGHT_ROWS", nights)


if __name__ == "__main__":
    assert len(cli.parse(fixture(), "gulf")[0]) == 18
    assert len(cli.parse(fixture("bayswater"), "bayswater")[0]) == 27
    print("[PASS] fixtures")
    data = cli.lookup(["bayswater"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["total"] == 27
    print("[PASS] live Bayswater", data["meta"]["latest_data"])
