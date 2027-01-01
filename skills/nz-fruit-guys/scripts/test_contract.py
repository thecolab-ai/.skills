#!/usr/bin/env python3
"""Verify trimmed selectors with synthetic store data."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/box.html").read_text(encoding="utf-8")


def query(page, name="work"):
    with patch.object(cli, "fetch", side_effect=[page]):
        return cli.run([name, "--json"])


def fixtures():
    data = query(PAGE)
    first, second = data["results"]
    assert data["meta"]["total"] == 2 and data["meta"]["retrieved_at"].endswith("Z")
    assert first["gst"] == "+ GST" and first["price"] == "$12"
    assert second["gst"] == "incl. GST" and second["size"] == "Fruit & Veg"
    assert data["meta"]["day_options"] == ["Friday"]
    assert cli.closure(PAGE, date(2026, 11, 30)) is None
    assert cli.closure(PAGE, date(2026, 12, 1))["message"] == "Break Coming soon"
    assert cli.closure(PAGE, date(2026, 12, 20))["message"] == "Break No deliveries"
    assert cli.closure(PAGE, date(2027, 1, 3))["message"] == "Break No deliveries"
    assert cli.closure(PAGE, date(2027, 1, 4)) is None
    home = PAGE.replace("for Work", "for Home").replace('class="fg-closure-bar', 'class="unused')
    assert query(home, "home")["meta"]["closure_notice"] is None
    plans = ('<div class="fg-choices fg-choices--pill"><button>One-off</button>'
             '<button>Every fortnight</button><button disabled>Monthly</button></div>'
             '<p class="fg-note">Renews automatically. Pause &amp; resume.</p>')
    result = query(PAGE.replace("</html>", plans + "</html>"), "“Wōrk”")
    meta = result["meta"]
    assert meta["frequency_options"] == ["One-off", "Every fortnight"]
    assert meta["renewal_note"] == "Renews automatically. Pause & resume."
    assert meta["skipped"] == ["Monthly"] and meta["partial"]
    with patch.object(cli, "run", return_value=result), redirect_stdout(StringIO()) as out:
        assert cli.main(["work"]) == 0
    assert all(value in out.getvalue() for value in ("Every fortnight", "Renews automatically", "Skipped 1", "Monthly"))
    assert query(PAGE + plans.replace("fg-note", "other"))["error"]["code"] == 6
    unrelated = plans.split("<p")[0] + '<div>Delivery</div><p class="fg-note">Order before 9am</p>'
    assert query(PAGE.replace("</html>", unrelated + "</html>")).get("error", {}).get("code") == 6
    assert query(PAGE.replace("</html>", "<!--" + plans + "--></html>"))["meta"]["frequency_options"] is None
    assert data["meta"]["frequency_options"] is None
    days = query(PAGE.replace("Fri</button>", 'Fri</button><button data-fg-value="Tuesday">Wed</button>'))
    assert days["meta"]["day_options"] == ["Friday"] and days["meta"]["skipped"] == ["Tuesday"]


def hostile():
    first = PAGE[PAGE.index("<button"):PAGE.index("</button>") + len("</button>")]
    conflict = PAGE.replace(first, first + first.replace("$12", "$18"))
    result = query(conflict)
    assert result["meta"]["skipped"] == ["Little (8+ pieces)"] * 2
    assert [r["size"] for r in result["results"]] == ["Fruit & Veg"]
    for body in (PAGE.replace("+ GST", ""), PAGE.replace("8+", "9+", 1), PAGE.replace("$12", ""),
                 PAGE.replace("$12", "$1�"), PAGE.replace('<button ', '<button style="display:none" ', 1),
                 PAGE.replace("$12", "<del>$12</del>"), PAGE.replace("$12", "<span hidden>$12</span>")):
        result = query(body)
        m = result["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"][0].startswith("Little")
        assert "Little" in m["warning"] and m["total"] == 1
        assert result["results"][0]["price"] == "$21.50"
    for body in ("", PAGE[:-10], PAGE.replace("NZD", "AUD"), PAGE.replace("Work", "Home"),
                 PAGE.replace("GST", "other"), PAGE.replace("</button>", "", 1), PAGE.replace("Varies", "�"),
                 PAGE.replace("Fri</button>", "Tue</button>"), PAGE.replace("Courier", "Other"),
                 PAGE.replace("2027-01-03", "2026-12-03"), PAGE.replace("In season now", "Previously"),
                 PAGE.replace("</html>", '<a rel="next"></a></html>')):
        result = query(body)
        assert not result["results"] and result["error"]["code"] == 6
    assert query(PAGE, "milk")["error"]["code"] == 2
    assert query(cli.nzfetch.Blocked("block"))["error"]["code"] == 4
    assert query(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = query(cli.nzfetch.RateLimited("429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"


def check_redirects():
    url = cli.BASE + cli.BOXES["work"]
    body = PAGE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url + "/")):
        assert cli.fetch(url) == body
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.BASE + cli.BOXES["home"])):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
