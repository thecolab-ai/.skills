#!/usr/bin/env python3
"""Offline command and source contracts."""
import io
import json
from contextlib import redirect_stdout
import sys
from pathlib import Path

import cli
from smoke_test import FIXTURES, check_fixture, invoke
from datetime import datetime
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_cards():
    park = "rotorua"
    url = "https://rotorua.skyline.co.nz/opening-hours/"
    page = (FIXTURES / "rotorua.html").read_text()

    def read(body, key=park):
        with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), patch.object(
                cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url)):
            return invoke(key)

    altered = page.replace("Market Kitchen Café", "Market Kitchen Cafe").replace(" - The Store", " – The Store")
    code, data = read(altered, "“Rōtorua”")
    assert not code and data["results"][-1]["attraction"] == "iNZpired – The Store"
    assert data["meta"]["skipped"] == [] and not data["meta"]["partial"]
    for bad in (page.replace("9:00am", "", 1), page.replace("9:00am", "29:00am", 1),
                page.replace(">Closed<", "><", 1), page.replace("9:00am", "\ufffd", 1),
                page.replace("_openHours\"", "_missing\"", 1)):
        code, data = read(bad)
        m = data["meta"]
        assert not code and m["partial"] and m["skipped"] == ["Gondola"] and m["skipped_count"] == 1
        assert m["returned"] == len(data["results"]) == 9 and m["total"] == 10
        assert data["results"][0]["attraction"] == "Luge"
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", url)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([park]) == 0
    assert "Skipped | 1 | Gondola" in out.getvalue() and "Luge |" in out.getvalue()
    unnamed = read(page.replace(">Gondola<", "><", 1))[1]
    assert unnamed["meta"]["skipped"] == ["Card 1 (unreadable title)"] and len(unnamed["results"]) == 9
    assert read(page.replace("9:00am - 10:00pm", "9:00am or 10:00pm", 1))[1]["meta"]["skipped"] == ["Gondola"]
    split = "9:00am – 1:00pm<br/>3:00pm – 5:00pm"
    data = read(page.replace("9:00am - 10:00pm", split, 1))[1]
    assert data["results"][0]["published_hours"] == split.replace("<br/>", " ")
    for hours in ("9:00am – 1:00pm<br/>3:00 – 5:00", "9:00am - 0:30pm", "Closed until 29:00am"):
        assert read(page.replace("9:00am - 10:00pm", hours, 1))[1]["meta"]["skipped"] == ["Gondola"]
    until = read(page.replace("9:00am - 10:00pm", "9:00am until 10:00pm", 1))[1]
    assert until["results"][0]["published_hours"] == "9:00am until 10:00pm"
    assert read(page.replace("_openHours\"", "_changed\""))[0] == 6


def check_empty():
    import re
    url = "https://rotorua.skyline.co.nz/opening-hours/"
    page = (FIXTURES / "rotorua.html").read_text()
    blank = re.sub('<div class="x_openHoursCard .*?</div></div>', "", page, flags=re.S)
    hidden = "<!--" + blank.split("</html>")[0] + "--></html>"
    for body in (blank, hidden):
        with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url)):
            assert invoke("rotorua")[0] == 6


if __name__ == "__main__":
    check_empty()
    check_cards()
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 25, 0, 1)), patch.object(
        cli.nzfetch, "fetch_bytes", return_value=((FIXTURES / "queenstown.html").read_bytes(),
                                                   "text/html", "https://queenstown.skyline.co.nz/opening-hours/")
    ):
        code, board = invoke("queenstown")
        assert not code and board["meta"]["local_date"] == "2026-12-24"
        assert "Yesterday" in board["meta"]["notice"]
    cafe = (FIXTURES / "queenstown.html").read_text().replace("Café", "Cafe")
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(cafe.encode(), "text/html",
                                                      "https://queenstown.skyline.co.nz/opening-hours/")):
        assert "Skyline Cafe" in invoke("queenstown")[1]["meta"]["notice"]
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
