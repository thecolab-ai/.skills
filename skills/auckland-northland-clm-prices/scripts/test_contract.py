#!/usr/bin/env python3
"""Check table boundaries, headers, prices and unavailable sources."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGE, cli, fixture
from contract_test import audit_skill


def check(page, expected, *args):
    with patch.object(cli, "fetch_text", side_effect=[page]) as fetch:
        data = cli.lookup(["cameron", *args, "--json"])
        assert data.get("error", {}).get("code", 0) == expected, data
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
        if page is None:
            fetch.assert_not_called()
        return data


def checks():
    fixture()
    assert cli.lookup(["unknown"])["error"]["code"] == 2
    for query, code in (("Whangārei", "whangarei"), ("Ōtāhuhu", "otahuhu")):
        page = PAGE.replace(cli.CENTRES["cameron"][1], cli.CENTRES[code][1])
        with patch.object(cli, "fetch_text", return_value=page):
            assert cli.lookup([query])["results"] == cli.lookup([code])["results"]
    check(None, 2, "--item", " ")
    broken = PAGE.replace("$7.50", "")
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_text", return_value=broken), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(out):
            assert cli.main(["cameron", "--item", "10-pass priceX"] + flags) == 6, out.getvalue()
        assert "No verified match" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    check('<link rel="alternate next" href="/more">' + PAGE, 6)
    check(PAGE, 2, "--item", "unknown")
    assert check(PAGE, 0, "--item", "aDuLt")["meta"]["returned"] == 2
    for new in ("", "$7.5", "–$7.50", "<del>$8</del> $7.50", "7.50", "$7.50\ufffd", "$7.50</td><td>$8"):
        bad = PAGE.replace("$7.50", new)
        result = check(bad, 0)
        assert result["meta"]["returned"] == 2 and result["meta"]["partial"]
        assert result["meta"]["skipped"] == ["Casual Visits row 1: Adult Swim"]
        assert check(bad, 6, "--item", "10-pass priceX")["meta"]["partial"]
    for attr in ('style="display:none"', 'style="visibility: hidden"', 'hidden', 'aria-hidden="true"'):
        page = PAGE.replace("<tr><td>Adult Swim", f"<tr {attr}><td>Adult Swim")
        data = check(page, 0)
        assert data["meta"]["skipped"] == ["Casual Visits row 1: Adult Swim"]
        assert data["meta"]["partial"] and data["meta"]["returned"] == 2
        data = check(PAGE.replace("<table ", f"<table {attr} ", 1), 0)
        assert data["meta"]["skipped"] == ["Table 1: Casual Visits"]
        assert data["meta"]["partial"] and data["meta"]["returned"] == 1
    for old in ("10-Pass Price", "<th>Price</th>", "Casual Visits"):
        data = check(PAGE.replace(old, ""), 0)
        assert data["meta"]["partial"] and data["meta"]["returned"] == 1
        assert data["results"][0]["section"] == "Visit Passes"
    data = check(PAGE.replace("*Concessionary applies", "Note applies"), 0)
    assert data["meta"]["skipped"] == ["Missing concession note"]
    for bad in ("", PAGE[:-15], PAGE.replace("Cameron", "Other"), PAGE.replace("</table>", "", 1),
                PAGE.replace("<table", "<div"), PAGE + '<a rel="next">More</a>'):
        check(bad, 6)
    cols = cli.headings("<td></td><td></td><td>CSC</td>", "kauri-coast", "Kauri Passes")
    assert cols == [None, "CSC"]
    two = "<p>$8.80 - 1 Child</p><p>$12.60 - 2 Children</p>"
    data = check(PAGE.replace("$7.50", two), 0)
    assert data["results"][0]["rates"][0]["listed"] == "$8.80 - 1 Child $12.60 - 2 Children"
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert check(limited, 4)["error"]["retry_after"] == "30"


def centre_and_notes():
    for name, code in [
        ("Whangārei Aquatic Centre", "whangarei"),
        ("“Pt. Erin–Pool”", "point-erin"),
        ("Mt Albert", "mount-albert"),
        ("Cameron Pool and Leisure Centre", "cameron"),
        ("Ōtāhuhu Pool and Leisure Centre", "otahuhu"),
        ("Kauri Coast Pool", "kauri-coast"),
    ]:
        slug, title = cli.CENTRES[code]
        page = PAGE.replace(cli.CENTRES["cameron"][1], title)
        with patch.object(cli, "fetch_text", return_value=page) as fetch:
            data = cli.lookup([name, "--item", "Child"])
            assert data["results"][0]["item"] == "Child", data
            assert fetch.call_args.args[0] == f"{cli.BASE}/{slug}/prices/"
    notice = "<p>Please be aware that some services fees have increased<br />after review.</p>"
    updated = PAGE.replace("<h1>Casual Visits</h1>", "<h1>Casual Visits</h1>" + notice)
    assert cli.clean(notice) in check(updated, 0)["meta"]["notes"]
    assert cli.clean(notice) not in check(PAGE.replace("</main>", notice + "</main>"), 0)["meta"]["notes"]
    card = PAGE.replace("Adult Swim", "Adult with Community Service Card", 1)
    assert check(card, 0, "--item", "community services card")["results"][0]["item"] == "Adult with Community Service Card"
    plural = card.replace("Service Card", "Services Card")
    for term in ("services card", "community services", "community service card"):
        assert check(plural, 0, "--item", term)["results"][0]["item"] == "Adult with Community Services Card"
    corrected = updated.replace("services fees", "service fees")
    assert cli.clean(notice).replace("services fees", "service fees") in check(corrected, 0)["meta"]["notes"]
    for bad in (updated.replace("<p>Please", "<p hidden>Please"),
                updated.replace("Please be aware", "<s>Please be aware</s>")):
        info = check(bad, 0)["meta"]
        assert info["skipped"] == ["Unreadable condition"] and cli.clean(notice) not in info["notes"]


def check_redirects():
    url = cli.BASE + "/whangarei-aquatic-centre/prices/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/"))
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.BASE + "/parnell-baths/prices/")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    import cli
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    centre_and_notes()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
