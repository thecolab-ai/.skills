#!/usr/bin/env python3
"""Check reduced and live Brisbane library hours."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
REGULAR, SEASON = SAMPLE["regular"], SAMPLE["season"]


def table(tag, title, rows):
    return f'<{tag}>{title}</{tag}><table class="table"><tbody>{rows}</tbody></table>'


def page():
    html = f'<html><link href="{cli.URL}" rel="canonical"/><main><h2>Regular opening hours</h2>'
    html += table("h4", "Level 1", REGULAR)
    for level in ("Levels 2 &amp; 3", "Level 4", "Anzac Square &amp; Memorial Galleries"):
        html += table("h4", level, f"<tr><td>Sample {level}</td><td>10am – 5pm</td></tr>")
    html += table("h2", cli.SEASON, SEASON)
    html += table("h2", cli.PUBLIC, "<tr><td>Library Shop</td><td>9am – 4pm</td></tr>")
    html += table("h2", cli.EXCEPTIONS, "<tr><td>Christmas Day (25 Dec)</td><td>Closed</td></tr>")
    return html + "</main></html>"


def fixture():
    rows, m = cli.parse(page())
    assert len(rows[0]["hours"]) == 3 and not m["partial"] and m["total"] == 7
    assert rows[-1]["periods"][1] == dict(label="2–3 Jan", hours=["Sat: Closed; Sun: 10am – 4pm"])
    assert m["holiday_notes"][-1]["hours"] == ["Closed"]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture reduced rows")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        m = data["meta"]
        assert m["returned"] + m["notes_count"] == m["total"] > 0 and not m["skipped"]
        print("[PASS] live", m["total"], m["warnings"])
