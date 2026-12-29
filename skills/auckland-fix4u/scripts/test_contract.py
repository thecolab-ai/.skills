#!/usr/bin/env python3
"""Verify dates, options and refusal paths offline."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, SHORT, check_fixture


def run(query, code, page=PAGE):
    output = StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]), patch.dict(cli.TABLES, SHORT), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), redirect_stdout(output):
        assert cli.main(["iphone-screen", query, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] == cli.BASE + "iphone-screen-prices/"
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    data = run("pLuS", 0)
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["prices"]["OLED"] == "$190"
    assert cli.price("$199 OLED", "Screen") == "$199 OLED"
    run("unknown", 2)
    run(" ", 2)
    assert run("Plús", 0, PAGE.replace("$190", '$190 <a href="/"><u>Book</u></a>'))["results"][0]["prices"]["OLED"] == "$190"
    assert "year old" in str(run("phone", 0, PAGE.replace("2026", "2025")))
    for old, new in (("2026", "2027"), ("include GST", "exclude GST"),
                     ("NZD", "AUD"), ("TFT LCD", "LCD"),
                     ("Phone Two / Plus", "Phone One"),
                     ("</html>", ""), ("<html>", '<a rel="next">'), ("</tbody>", "")):
        run("phone", 6, PAGE.replace(old, new))
    run("phone", 6, '<link rel="alternate next" href="/more">' + PAGE)
    run("phone", 6, "")
    run("phone", 5, cli.nzfetch.FetchError("timeout"))
    run("phone", 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run("phone", 4, limited)["error"]["retry_after"] == "60"


def check_models():
    for model, query in [
        ("iPhone 13 Pro Max", "“iPhone13–ProMax”"),
        ("iPhone 7 / 7 Plus / 8 / 8 Plus", "iPhone 8+"),
        ("Galaxy S23 Ultra", "Samsung Galaxy S23 Ultra"),
        ("Galaxy S22 Plus", "S22+"),
        ("Galaxy A02 / A02s / A12", "Samsung A12"),
        ("Galaxy A02 / A02s / A12", "Samsung Galaxy A12"),
        ("Galaxy Note 2 / 3 / 4", "Galaxy Note 4"),
        ("Surface Go 2 (1926)", "Microsoft Surface Go 2"),
        ("iPad 10.2-inch (9th gen, 2021) Model A2602", "iPad 9th gen"),
        ("iPad 10.2-inch (9th gen, 2021) Model A2602", "iPad 9th gen, 2021"),
        ("iPad (6th gen, 2018)", "iPad 6th gen"),
        ("iPad (2nd / 3rd / 4th gen)", "iPad 3rd gen"),
        ("iPad Air 13-inch (Air 6 / Air 7)", "iPad Air 7"),
        ("iPad Air 11-inch (Air 6 / Air 7)", "Apple iPad Air 6"),
        ("Surface Pro 5 or 2017", "Microsoft Surface Pro 2017"),
        ("iPhone 15 Plus", "Apple iPhone15+"),
        ("iPhone SE (2020, 2022)", "iPhone SE 2022"),
    ]:
        page = PAGE.replace("Phone One", model)
        assert [r["model"] for r in run(query, 0, page)["results"]] == [model]
    page = PAGE.replace("Phone One", "iPhone 12 Pro Max").replace("Phone Two / Plus", "iPhone 12 / 12 Pro")
    assert run("iPhone 12 Pro", 0, page)["meta"]["returned"] == 2
    run("iPhone 12+", 2, page)
    run("Galaxy 12 Pro", 2, page)
    run("iPad Air 8", 2, PAGE.replace("Phone One", "iPad Air 11-inch (Air 6 / Air 7)"))
    run("13 Pro", 2, PAGE.replace('data-model="phone one"', 'data-model="iphone 13 pro"'))
    fine = '<p>Screen repairs are covered by FIX4U’s <a href="https://fix4u.co.nz/warranty/">3-month repair warranty</a>.</p>'
    assert "3-month repair warranty" in run("One", 0, PAGE.replace("</div>", fine + "</div>"))["meta"]["note"]
    assert "warranty" not in run("One", 0)["meta"]["note"]
    for bad in (PAGE.replace("OLED</th>", "<del>OLED</del></th>"),
                PAGE.replace("Example series", "<s>Example series</s>"),
                PAGE.replace("</div>", "<del>" + fine + "</del></div>")):
        run("One", 6, bad)


def check_partial():
    for old, new, skipped in [
        ("$123", "123", "Phone One"), ("—", "", "Phone One"),
        ("<td>$190</td>", "", "Phone Two / Plus"),
        ("$123", "<del>$123</del>", "Phone One"),
        ('<th scope="row">Phone One</th>', '', "Model row 1"),
        ("$123", "\ufffd", "Phone One"),
        ('data-model="phone one"', 'hidden', "Phone One"),
        ('data-series="example" data-model="phone one"', 'data-model="phone one"', "Phone One"),
    ]:
        page = PAGE.replace(old, new)
        result = run("phone", 0, page)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == [skipped]
        assert meta["total"] == 2 and meta["returned"] == 1 and result["results"][0]["model"] != skipped
        assert run("Phone One" if skipped == "Model row 1" else skipped, 6, page)["meta"]["skipped"] == [skipped]
    with patch.object(cli, "fetch_text", return_value=PAGE.replace("$123", "?")), patch.dict(cli.TABLES, SHORT), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), \
            redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
        assert cli.main(["iphone-screen", "phone"]) == 0
        assert "Phone Two / Plus" in out.getvalue() and "Skipped 1: Phone One" in err.getvalue()
    repeated = PAGE.replace("</tbody>", '<tr data-series="example" data-model="phone one">'
                            '<th scope="row">Phone One</th><td>$111</td><td>$123</td></tr></tbody>')
    with patch.dict(SHORT, {"iphone-screen": ("iphone-screen", 3, SHORT["iphone-screen"][2])}):
        data = run("phone", 0, repeated)
        assert data["meta"]["skipped"] == ["Phone One", "Phone One"]
        assert [r["model"] for r in data["results"]] == ["Phone Two / Plus"]
    run("phone", 6, PAGE.replace("$", ""))
    run("phone", 6, PAGE.replace('<tr data-series="example" data-model="phone one">', ''))


def check_redirects():
    url = cli.BASE + "iphone-screen-prices/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/"))
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.BASE + "iphone-battery-prices/")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        check_models()
        check_partial()
        report["checks"].extend(["table headers", "price month", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
