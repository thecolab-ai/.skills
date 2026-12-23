#!/usr/bin/env python3
"""Offline Batteries Direct Australia checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def encoding_checks():
    cards = (Path(__file__).resolve().parents[1] / "tests/fixtures/search.html").read_bytes()
    latin = "text/html; charset=iso-8859-1"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for args, body, key in ((["product", ITEM], PAGE.encode(), "title"),
                                (["search", "cr2032"], cards, "preview")):
            spaced = body.replace(b"Duracell ", b"Duracell\xa0")
            fetch.return_value = spaced, latin, ""
            code, doc = run(*args)
            assert not code and doc["results"][0][key].startswith("Duracell DL2032")
            fetch.return_value = body.replace(b"Duracell", "Café".encode()), latin, ""
            assert run(*args)[1]["results"][0][key].startswith("Café ")
            fetch.return_value = spaced, "text/html; charset=utf-8", ""
            assert run(*args)[0] == 6
            fetch.return_value = body.replace(b"Duracell", b"\x81"), latin, ""
            assert run(*args)[0] == 6


def hostile_checks():
    with patch.object(cli, "fetch_page", return_value=PAGE) as fetch:
        for args in (["search", ""], ["product", "../" + ITEM], ["product", "fake"],
                     ["search", "AA", "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("product", "39")[0] == 6
        for key in ("</html>", "Model No", "Description", "2PC", "inc GST.", "$12", "product_id", "</td>"):
            fetch.return_value = PAGE.replace(key, "", 1)
            assert run("product", ITEM)[0] == 6, key
        specs = {"Voltage(V)": "3V", "Capacity(Ah)": "230mAh",
                 "Length(mm)": "20", "Width(mm)": "20", "Height(mm)": "3.2"}
        extra = "".join(f'<tr><td width="25%">{k}</td><td colspan=2>{v}</td></tr>' for k, v in specs.items())
        prefixed = PAGE.replace("<h1>Duracell", "<h1>Coin cell Duracell").replace("</table>", extra + "</table>")
        fetch.return_value = prefixed
        code, doc = run("product", ITEM)
        assert not code and doc["results"][0]["title"] == "Duracell DL2032/CR2032"
        assert specs.items() <= doc["results"][0]["specifications"].items()
        missing = PAGE.replace("Duracell DL2032/CR2032", "").replace(
            '<tr><td width="25%"><b>Description</b></td><td colspan=2></td></tr>', "")
        fetch.return_value = missing
        code, doc = run("product", ITEM)
        assert not code and doc["results"][0]["title"] is None and doc["results"][0]["model"] == "DL2032B2"
        for page in (PAGE, prefixed, missing):
            fetch.return_value = page.replace("DL2032B2<br>", "DIFFERENT<br>")
            assert run("product", ITEM)[0] == 6
        fetch.return_value = prefixed.replace("CR2032</h1>", "CR2032 Extra</h1>")
        assert run("product", ITEM)[0] == 6
        cards = (Path(__file__).resolve().parents[1] / "tests/fixtures/search.html").read_text()
        fetch.return_value = cards
        code, doc = run("search", "CR2032")
        assert not code and doc["meta"]["paging_complete"] is None
        assert doc["results"][0]["product_id"] == ITEM and doc["meta"]["returned"] == 1
        assert run("search", "another")[0] == 6
        for value in (cards.replace("QUICK ADD", ""), cards.replace("</html>", "?page=2</html>"),
                      cards.replace("single_trend_label", "item"), cards.replace("$12", "")):
            fetch.return_value = value
            assert run("search", "cr2032")[0] == 6
        slug = cards.replace("/27133/.html", "/27133/battery-1/2aa-(bulk).html")
        start = cards.index('<div class="single_trend">')
        end = cards.index("<p>Didn't find")
        broken = cards[start:end].replace("27133", "27134").replace("Duracell", "\ufffd")
        empty = cards[:start] + (
            '<div class="mixitup_items clearfix"><div class="row"></div></div>'
            '<div class="row"></div><div class="row"><div><h2>Didn\'t find what your looking for?</h2></div></div></html>')
        missing = ("<html><h1> </h1><p>No Price has been entered for this item.</p>"
                   "<td><b>Model No</b></td><td><b></b></td></html>")
        fetch.side_effect = [slug, cards[:end] + broken + cards[end:], empty, missing]
        replies = [run("search", "cr2032") for _ in range(3)] + [run("product", "99999999")]
        codes = [code for code, _ in replies]
        assert codes == [0, 0, 2, 2], codes
        assert replies[0][1]["results"][0]["url"].endswith("/27133/battery-1/2aa-(bulk).html")
        meta = replies[1][1]["meta"]
        assert meta["partial"] and meta["skipped"] == ["27134"] and meta["returned"] == 1
        fetch.side_effect = None
        fetch.return_value = cards.replace('<div style="height:100px;">Duracell DL2032/CR2032...</div>', "")
        code, doc = run("search", "cr2032")
        assert not code and doc["results"][0]["preview"] is None
        fetch.return_value = cards[:start] + cards[end:]
        assert run("search", "cr2032")[0] == 6
        fetch.return_value = ""
        assert run("product", ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run("product", ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("product", ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("product", ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("product", ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        encoding_checks()
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["product IDs, GST and units", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
