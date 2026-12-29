#!/usr/bin/env python3
"""Offline timetable and alert checks."""
import io
import re
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import NOW, PAGE, ROOT, fixtures
from contract_test import run_contract_test


def check(code, page=PAGE, args=()):
    with patch.object(cli, "fetch_page", side_effect=[page]), patch.object(cli.nztime, "now", return_value=NOW):
        data = cli.run([*args, "--json"])
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    assert data.get("error", {}).get("code", 0) == code, data
    if code:
        assert data["results"] == []
    return data


def checks():
    fixtures()
    meta = check(0)["meta"]
    assert meta["paging_complete"] and meta["total"] == 5 and meta["latest_data"] is None
    assert meta["zone"] == "Pacific/Auckland" and meta["notices"][0]["last_published"].startswith("2024-12")
    regular = re.sub("<section .*?<main>.*?</table>", "<main>", PAGE, count=1, flags=re.S)
    assert check(0, regular)["meta"]["dated_hours"] == []
    visit = ('<p>Splash Palace<br>1 Test Street<br>Invercargill 9999</p>'
             '<h2>Visit us</h2><p>Example parking.</p><a href="tel:123">123</a>')
    assert check(0, PAGE.replace("</main>", visit + "</main>"))["meta"]["visit"] == {
        "phone": "123", "parking": "Example parking.", "address": "1 Test Street, Invercargill 9999"}
    assert not any(meta["visit"].values()) and not meta["partial"]
    damaged = PAGE.replace("</main>", visit + "</main>").replace("3pm to 5pm", "TBC")
    with patch.object(cli, "fetch_page", return_value=damaged), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1 Leisure Pool" in out.getvalue() and "Example parking." in out.getvalue()
    check(6, "<!--" + PAGE.removesuffix("\n").removesuffix("</html>") + "--></html>")
    check(6, PAGE.replace("10am to 11am", "TBC").replace("1pm to 2pm", "TBC"))
    variants = PAGE.replace("Liquid Cafe", "“Liquid Café”").replace("Monday to Friday", "Mōnday—to—Friday")
    variants = variants.replace("–", "—")
    assert not check(0, variants)["meta"]["partial"]
    # A bad intervening row must not hide a second answer for Christmas Day.
    damaged = PAGE.replace("11am–2pm", "TBC")
    check(6, damaged.replace("Thursday 2 January 2025", "Wednesday 25 December 2024"))
    check(6, damaged.replace("Thursday 26 December 2024", "Tuesday 24 December 2024"))
    # A conflicting weekday row cannot be treated as a missing weekend alone.
    check(6, PAGE.replace("Saturday and Sunday", "Monday to Friday", 1))
    for old, new, area in (("3pm to 5pm", "", 2), ("9am to 7pm", "9am to 7.77pm", 0), ("<em>", "", 2),
                           ("Monday to Friday", "Mondays", 0), ("Waves and sprays running", "Other", 2)):
        data = check(0, PAGE.replace(old, new, 1))
        group = data["results"][area]
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert group["area"] in data["meta"]["skipped"][0]
        assert len(group["schedule"]) == len(cli.EXPECTED[group["area"]]) - 1
        assert data["meta"]["dated_hours"] == meta["dated_hours"]
    for old, new in (("</td>", ""), ("Wednesday 25", "Tuesday 25"), ("11am–2pm", "TBC"),
                     ("Normal hours resume", "")):
        data = check(0, PAGE.replace(old, new, 1))
        assert data["meta"]["skipped_count"] == 1 and "Dated hours" in data["meta"]["skipped"][0]
        assert len(data["meta"]["dated_hours"]) == 3 and data["meta"]["total"] == 5
    for old, new in (("</table>", ""), ("</html>", ""), ("</section>", ""),
                     ("Tuesday 24", "Monday 23"), ("CLOSED", "9am–10am"),
                     ("2024-12-10", "2025-12-10"), ("Example changes.", ""), ("Date", "Hours"),
                     ("Normal hours resume", "9am–10am"), ("<main>", '<main><a rel="next">')):
        check(6, PAGE.replace(old, new, 1))
    check(6, PAGE.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>'))
    check(6, "")
    check(2, args=["--area", "missing"])
    check(2, args=["--page", "2"])
    denied = cli.nzfetch.UnexpectedReply("blocked")
    denied.status = 405
    check(4, denied)
    check(4, cli.nzfetch.Blocked("403"))
    assert check(4, cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, cli.nzfetch.FetchError("timeout"))


def check_redirects():
    url, sample = cli.URL, PAGE
    body = sample.encode()
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", canonical)):
        assert cli.fetch_page(url) == sample
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", url + "/archive")):
        try:
            cli.fetch_page(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    checks()
    raise SystemExit(run_contract_test(ROOT))
