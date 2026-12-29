#!/usr/bin/env python3
"""Check all table shapes offline and the live price list."""
import json
from pathlib import Path

import cli


def page():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    nav, sections = [], []

    def row(values, tag):
        return "<tr>" + "".join(f"<{tag}>{v or ''}</{tag}>" for v in values) + "</tr>"

    for name, headers, items in data:
        slug = name.split()[0].lower()
        nav.append(f'<a href="#pc-{slug}">{name}</a>')
        body = "".join(row(v, "td") for v in items)
        sections.append(f'<div id="pc-{slug}"><h3>{name}</h3><table>'
                        f'<thead>{row(headers, "th")}</thead><tbody>{body}</tbody></table></div>')
    return (f'<html><link rel="canonical" href="{cli.URL}">All prices in NZD and shown as a guide.'
            + "".join(nav + sections) + "</html>")


def fixture():
    rows, skipped, count = cli.parse(page())
    assert len(rows) == 5 and not skipped and count == 4
    assert rows[0]["rates"] == {"Min": None, "Half Day": "$40", "Full Day": "$55", "Notes": None}
    assert rows[1]["rates"]["Notes"] == "+ 45c / km"
    assert rows[2]["rates"]["Notes"] == "$180 / month - incl. 1 clean"
    assert rows[3]["item"] == "Weekly" and rows[3]["rates"]["Price"] == "$107"
    assert rows[4]["rates"]["Price"] == "$32 / 0.3m³ · $90 / m³"


def main():
    fixture()
    print("[PASS] fixture: all three price formats")
    data = cli.lookup([])
    if "error" in data:
        err = data["error"]
        if err["code"] in (4, 5):
            print("[SKIP] live", err["message"])
            return 0
        print("[FAIL] live", err["message"])
        return err["code"]
    meta = data["meta"]
    assert meta["paging_complete"] and not meta["partial"], meta["skipped"]
    assert len(data["results"]) == meta["source_rows"] > 0
    print("[PASS] live", meta["source_rows"], "rows,", meta["categories"], "categories")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
