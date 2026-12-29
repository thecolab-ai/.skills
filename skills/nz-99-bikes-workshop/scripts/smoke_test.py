#!/usr/bin/env python3
"""Exercise trimmed NZ service table facts and the live listing."""
import json
from pathlib import Path

import cli


def fixture_page():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def row(values, cls="", tag="td"):
        cells = []
        for v in values:
            if v in ("Included", "Not Included"):
                icon = "check" if v == "Included" else "minus"
                v = f'<span class="{icon}-icon" aria-label="{v}"></span>'
            cells.append(f"<{tag}>{v}</{tag}>")
        return f'<tr class="{cls}">' + "".join(cells) + "</tr>"

    return (
        f"<html><link rel='canonical' href='{cli.BASE}'>"
        '<script>Shopify.currency = {"active":"NZD"};</script><main><table>'
        + row(["E-bike $39 Club Price"], tag="th")
        + row(["Service membership", *sample["packages"]], tag="th")
        + "".join(map(row, sample["features"])) + row(["Book A Service"])
        + row(["All E-bikes Require E-bike Add On"], "addon-header-row")
        + "".join(map(row, sample["addons"])) + row(["Book A Service"])
        + '</table><div class="table-disclaimer">Club Price test</div>'
        '<h3 class="section-title">Electric Scooter Servicing (Excl. all Parts)</h3><table>'
        + row(["Service", "Full Price", "Club Price"], tag="th")
        + row(sample["scooter"]) + row(["Book A Scooter Service"])
        + '</table><div class="table-disclaimer">Scooter test</div>'
        '<p class="small">^Standard part test</p><table>'
        + row(["", "Full Price", "Club Price", "With Service"])
        + '<tr class="service-addons-header"><td colspan="4">Electronic</td></tr>'
        + "".join(row(v, "service-options") for v in sample["repairs"])
        + "</table></main></html>"
    )


def fixture():
    rows, skipped, _ = cli.parse(fixture_page())
    assert len(rows) == 10 and not skipped
    assert rows[2]["features"]["Wheels Trued & Spokes Tensioned"] == "Included"
    assert rows[2]["features"]["Brake Bleed"] == "Not Included"
    assert rows[3]["features"]["Brake Bleed"] == "Included"
    assert rows[5]["club_price"] == "$39" and rows[7]["club_price"] == "$40"
    assert rows[6]["full_price"] == "$100" and rows[6]["club_price"] == "$80"
    assert rows[8]["club_price"] == "$100/hr" and rows[8]["with_service"] == "Not Included"
    assert rows[9]["with_service"] == "$40"


def main():
    fixture()
    print("[PASS] fixture: NZ workshop tables")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return error["code"]
    meta = data["meta"]
    assert meta["paging_complete"] and not meta["partial"], meta["skipped"]
    assert len(data["results"]) == meta["verified_prices"] > 0
    assert {"Packages", "Add-ons", "Scooters"} <= {r["section"] for r in data["results"]}
    print("[PASS] live", meta["returned"], "price rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
