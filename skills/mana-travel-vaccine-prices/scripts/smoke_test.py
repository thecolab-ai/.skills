#!/usr/bin/env python3
"""Check the Mana fee table and live page."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/prices.html").read_text()


def page(body=HTML):
    return dict(status="publish", link=cli.URL, title=dict(rendered="Travel Vaccine Pricing"),
                modified_gmt="2024-06-05T05:30:00", content=dict(rendered=body, protected=False))


def fixture():
    rows, skipped, charges, modified = cli.parse(page(), cli.datetime.now(cli.timezone.utc))
    assert len(rows) == 2 and not skipped and modified.year == 2024
    assert rows[0]["disease"] == "Example A & B (adult) *"
    assert rows[1]["price_per_dose"] == "$41.50"
    assert "$80 – $150" in charges[0] and "$180 to $250" in charges[1]


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and not data["meta"]["partial"]
    assert len(data["meta"]["appointments"]) == 2
    print("[PASS] published per-dose prices", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
