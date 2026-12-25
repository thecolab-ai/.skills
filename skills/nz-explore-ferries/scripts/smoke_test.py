#!/usr/bin/env python3
"""Check both departure points and the Friday express."""
import json
from pathlib import Path
import cli


def fixture():
    item = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    card = f'<div data-product-name="{item["product"]}"><div class="c-product-info__sub_heading">Price</div>'
    card += "".join(item["fare_template"].format(*row) for row in item["fares"])
    for heading, content in item["fields"]:
        card += f'<div class="c-product-info__sub_heading">{heading}</div>'
        card += f'<div class="c-product-info__times-content">{content}</div>'
    card += '<div class="c-product-info__fineprint"></div></div>'
    page = "<html>" + item["overview"] + card * 2
    for port, size in (("Auckland", 4), ("Man O' War", 3)):
        page += "<table>"
        for row in item["rows"][:size]:
            page += "<tr>" + "".join(f"<td>{c.format(port)}</td>" for c in row) + "</tr>"
        page += "</table>"
    return page + "There is no same-day return service from Coromandel to Man O’ War on Fridays.</html>"


if __name__ == "__main__":
    assert len(cli.parse(fixture(), "coromandel")[0]) == 5
    print("[PASS] fixture")
    data = cli.lookup(["coromandel"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["total"] == 5
    print("[PASS] live", data["meta"]["product"], data["meta"]["operating_season"])
