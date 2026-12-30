#!/usr/bin/env python3
"""Check reduced booking table markup and synthetic prices."""
from contextlib import redirect_stdout
import io
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]


def group(name, heading, number):
    rows = [("Matua", f"${number}.00"), ("Kaumatua/Kuia (card must be presented)", "$2.00"),
            ("Tamariki", "$1.00"), ("Preschool", "Free")]
    if name in ("general", "northland"):
        rows.append(("Whānau (2 matua + 2 tamariki)", "$7.00 (additional tamariki $1)"))
    rows.extend([("Spectators", "Free"), ("Ngā Puna (Monday &amp; Tuesday)", "$2.00")])
    if name != "general":
        rows.append(("Concession Eligibility", "register" if name == "uri" else "proof of address"))
    table = "".join(f'<tr><td class="cell">{k}</td><td class="cell">{v}</td></tr>' for k, v in rows)
    return f'<div class="paragraph">{heading}</div><table class="simple-table style-basic">{table}</table>'


PAGE = (SKILL / "tests/fixtures/booking.html").read_text(encoding="utf-8").replace(
    "<!--GROUPS-->", "".join(group(k, h, n) for n, (k, h) in enumerate(cli.GROUPS.items(), 1)))


def query(page=PAGE, *args):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", cli.URL)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        return cli.run([*args, "--json"])


def fixtures():
    data = query()
    assert data["meta"]["total"] == 4 and data["meta"]["retrieved_at"].endswith("Z")
    first, second = data["meta"]["weekly_hours"]
    assert first["site"] == "Ngā Puna" and "sessions" not in first
    assert second["sessions"][-1] == "11.00am to 1.00pm"
    assert [len(r["prices"]) for r in data["results"]] == [7, 7, 6, 6]
    for i, row in enumerate(data["results"], 1):
        assert query(PAGE, "--group", row["group"])["results"] == [row]
        assert row["prices"][0]["price"] == f"${i}.00"
    assert data["results"][-1]["conditions"] == "register"
    assert "Unacceptable" in data["meta"]["concession_notes"]


def check_groups():
    for alias in ("“Ngā–Uri o Parahirahi”", "NGA URI O PARAHIRAHI", cli.GROUPS["uri"]):
        assert query(PAGE, "--group", alias)["results"] == query(PAGE, "--group", "uri")["results"]
    maps = ('<div class="paragraph">Northland Resident’s Boundary Map</div><img src="/uploads/n.jpeg">'
            '<div class="paragraph">Local Residents Boundary Map</div><img src="/uploads/local_1.png">')
    page = PAGE.replace('<div class="paragraph">Boundary Map</div>', maps)
    general, north, local, uri = query(page)["results"]
    assert north["boundary_map_url"] == "https://www.ngawha.nz/uploads/n.jpeg"
    assert local["boundary_map_url"] == "https://www.ngawha.nz/uploads/local_1.png"
    assert "boundary_map_url" not in general and "boundary_map_url" not in uri
    assert "boundary_map_url" not in query(page.replace("/uploads/n.jpeg", "//other/n.jpeg"))["results"][1]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL + "?other")):
        assert cli.run([])["error"]["code"] == 6
    for old, new, skipped in (("$7.00", "", "general Whānau"),
                              (" (additional tamariki $1)", "", "general Whānau"),
                              ("card must be presented", "", "general Kaumatua/Kuia"),
                              ("Matua", "�", "general Matua"), ("register", "", "uri group (concession requirements)"),
                              ("Session 2", "Session 3", "Ngā Waiariki Session 2"),
                              ('class="cell"', 'class="other"', "Ngā Waiariki Session 1")):
        data = query(PAGE.replace(old, new, 1))
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"] == [skipped], m
        assert m["total"] == 4 and m["returned"] == (3 if old == "register" else 4)
        assert data["results"][1] == query()["results"][1]
        if skipped.startswith("general"):
            assert len(data["results"][0]["prices"]) == 6
        if skipped.endswith("Session 1"):
            assert m["weekly_hours"][1]["session_numbers"] == [2]
    assert query(PAGE.replace("register", ""), "--group", "uri")["error"]["code"] == 6
    raw = page.replace("$7.00", "", 1).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1: general Whānau" in out.getvalue() and north["boundary_map_url"] in out.getvalue()


def hostile():
    # A missing row must not shift the numbers of subsequent sessions.
    missing = PAGE.replace('<tr><td class="cell">Session 1</td><td class="cell">8.00am to 10.00am</td></tr>', '')
    data = query(missing)
    assert data["results"] and data["meta"]["skipped"] == ["Ngā Waiariki Session 1"]
    assert data["meta"]["weekly_hours"][1]["session_numbers"] == [2]
    middle = PAGE.replace("Session 2", "Session 3")
    assert query(middle)["meta"]["weekly_hours"][1]["session_numbers"] == [1, 3]
    assert query(missing.replace("11.00am", "7.00am"))["error"]["code"] == 6
    assert query(PAGE.replace("8.00am - 2.00pm", "8.00pm - 2.00pm"))["error"]["code"] == 6
    for bad in ("", PAGE[:-10], "<!--" + PAGE + "-->", PAGE.replace("11.00am", "9.00am"),
                PAGE.replace("Open<br", "Temporarily closed<br"),
                PAGE.replace("Wednesday", "Thursday", 1), PAGE.replace("GENERAL ADMISSION", "LOCAL"),
                PAGE.replace("within 12 months", ""), PAGE.replace('class="cell"', 'class="other"'),
                PAGE.replace("</html>", '<link rel = "next" href="?page=2"></html>'),
                PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        result = query(bad)
        assert not result["results"] and result["error"]["code"] == 6
    assert query(PAGE, "--group", "missing")["error"]["code"] == 2
    assert query(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert query(cli.nzfetch.Blocked("block"))["error"]["code"] == 4
    error = query(cli.nzfetch.RateLimited("429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    check_groups()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
