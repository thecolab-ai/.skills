#!/usr/bin/env python3
"""Exercise the parser before making one live request."""
import contextlib
import io
import json
from pathlib import Path
import cli


def sample():
    qld = (Path(__file__).parents[1] / "tests/fixtures/qld.html").read_text().strip()
    dates = qld.split("<ul>")[1].split("</ul>")[0]
    sections = [qld]
    for code, name in cli.STATES.items():
        if code == "QLD":
            continue
        extra = "<li>Event (date TBC): Example</li>" if code == "VIC" else ""
        sections.append(f"<h2>{name}</h2><ul>{dates}{extra}</ul>")
    return ('<h1 class="page-title">2027 public holidays</h1>' + "".join(sections)
            + "Content last updated: 2026-12-18</html>")


def check_fixture():
    rows, stamp = cli.parse_guide(sample(), 2027)
    assert stamp == "2026-12-18" and len(rows) == 81
    assert rows[7]["date"] == "2027-08-11" and "Brisbane" in rows[7]["holiday"]
    assert rows[8]["state"] == "QLD" and "6 pm" in rows[8]["holiday"]
    assert any(r["date"] is None and r["state"] == "VIC" for r in rows)


def main():
    check_fixture()
    print("[PASS] fixture regional, part-day and unconfirmed dates")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(["2027", "--state", "QLD", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data.get("error")
    assert data["meta"]["guide_total"] > len(data["results"]) >= 10
    assert all(r["state"] == "QLD" for r in data["results"])
    assert any(r["date"] == "2027-12-25" and "Christmas" in r["holiday"] for r in data["results"])
    print("[PASS] live 2027 Queensland Christmas Day and guide counts")


if __name__ == "__main__":
    main()
