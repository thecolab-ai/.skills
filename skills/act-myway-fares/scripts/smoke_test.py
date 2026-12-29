#!/usr/bin/env python3
"""Exercise all sections offline and check one live fare page."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

S = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T14:00:00+00:00")


def paragraphs(lines):
    return "".join(f"<p>{line}</p>" for line in lines)


def section(title, rows):
    return (f'<a class="uikit-accordion__title test">{title}</a>'
            f'<div><h3>{title}</h3>{paragraphs(rows)}</div>')


def fixture():
    parts = ['<html><script>{"dateModified": "2026-08-03"}</script>', paragraphs(S["intro"]),
             '<h2 id="fares">Fares</h2><p id="fares">The following fares came into effect on Monday 5 January 2026.</p>',
             '<div class="uikit-accordion">']
    for key, title in cli.TITLES.items():
        lines = list(S[key])
        if key not in ("ticket", "card"):
            lines.extend(S["daily"])
            if key == "tertiary":
                lines.append(S["change"])
            lines.extend(S["monthly"])
            if key == "school":
                lines.append("*Example gazetted school days")
        parts.append(section(title, lines))
    parts.extend(['</div><h2 id="conditions">MyWay+ conditions</h2>', paragraphs([*S["conditions"], S["change"]]),
                  '<div class="uikit-accordion">', section(cli.POLICIES[0], [S["intro"][-1]]),
                  section(cli.POLICIES[1], ["Example discount does not apply to daily fare caps."]),
                  '</div><h2 id="infringements">Infringements</h2></html>', 'Page generated: 24 December 2026 00:33:35'])
    return "".join(parts)


def check_fixture():
    rows, meta = cli.parse(fixture(), NOW)
    assert rows[0]["lines"][0] == "Peak: $3.11" and rows[4]["lines"][1] == "Single: $5.11"
    assert meta["effective_from"] == "2026-01-05" and meta["page_generated"].endswith("+11:00")
    print("[PASS] fare sections and dates")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--category", "school", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    row, = data["results"]
    assert row["category"] == "school" and any("gazetted" in line for line in row["lines"])
    print("[PASS] live school fares", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
