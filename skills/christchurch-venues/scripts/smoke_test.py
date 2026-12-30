#!/usr/bin/env python3
"""Exercise the event index and details."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    index, page = [(root / f).read_text() for f in ("sitemap.xml", "event.html")]
    query = ["--event", "foo-fighters"]
    with patch.object(cli, "fetch") as fetch:
        assert run("--search", "-")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = index
        found = run("--search", "FOO fight")[1]
        assert found["meta"]["indexed"] == 2 and found["meta"]["matches"] == 1
        assert run("--event", "bad")[0] == run("--search", "missing")[0] == 2
        fetch.side_effect = [index, page]
        code, result = run(*query)
        assert not code and result["meta"]["latest_data"] == "2026-12-16"
        event, = result["results"]
        assert event["headline_date"] == "2027-01-19" and event["headline_time"] == "6:00 pm"
        assert event["information"] == "Gates open 4.30pm Performance starts 6.30pm"
        assert cli.details(page, found["results"][0], cli.date(2027, 1, 20))["headline_date_past"]
        for withdrawn in ("<del>4.30pm</del>", "<s>4.30pm</s>5.00pm", "<strike>4.30pm</strike>",
                          "<span hidden>4.30pm</span>", '<span style="display: none">4.30pm</span>',
                          '<span style="text-decoration:line-through">4.30pm</span>', "<!--4.30pm-->"):
            fetch.side_effect = [index, page.replace("4.30pm", withdrawn)]
            code, result = run(*query)
            assert not code and result["results"][0]["information"] is None, withdrawn
            assert result["results"][0]["headline_time"] == "6:00 pm"
        doors = '<li class="flex items-center gap-2"><span class="text-offset-y">Doors open 5.00 pm</span></li>'
        four = page.replace('<li class="flex items-center gap-2"><img', doors + '<li class="flex items-center gap-2"><img')
        fetch.side_effect = [index, four]
        code, result = run(*query)
        assert not code, result
        show, = result["results"]
        assert show["doors_open"] == "Doors open 5.00 pm" and show["headline_time"] == "6:00 pm"
        assert show["venue"] == "One New Zealand Stadium" and show["information"] == event["information"]
        assert cli.details(four, found["results"][0], cli.date(2027, 1, 21))["headline_date_past"]
        fetch.side_effect = [index, four.replace("Doors open", "Other")]
        assert run(*query)[0] == 6
        no_place = "\n".join(line for line in page.splitlines() if "icon-pin.svg" not in line)
        fetch.side_effect = [index, no_place]
        unplaced, = run(*query)[1]["results"]
        assert unplaced["venue"] is None and unplaced["headline_time"] == "6:00 pm"
        no_time = "\n".join(line for line in page.splitlines() if "6:00" not in line)
        fetch.side_effect = [index, no_time]
        assert run(*query)[1]["results"][0]["headline_time"] is None
        start, end = "Tuesday, 19 January 2027", "Thursday, 21 January 2027"
        dates = start + " - " + end
        hours = page.replace("6:00 pm", "6:00 pm - 8:00 pm")
        for sample, last_day, last_time in (
                (hours, None, "8:00 pm"),
                (hours.replace(start, dates), "2027-01-21", "8:00 pm"),
                (no_time.replace(start, dates), "2027-01-21", None)):
            fetch.side_effect = [index, sample]
            code, result = run(*query)
            assert not code, result
            row, = result["results"]
            assert row["headline_date"] == "2027-01-19" and row["headline_end_date"] == last_day
            assert row["headline_time"] == ("6:00 pm" if last_time else None)
            assert row["headline_end_time"] == last_time and row["information"] == event["information"]
        for bad in (hours.replace("8:00 pm", "25:00 pm"), hours.replace("8:00 pm", "8:00 pm - 9:00 pm"),
                    page.replace(start, end + " - " + start), page.replace(start, dates.replace("21", "20"))):
            fetch.side_effect = [index, bad]
            assert run(*query)[0] == 6
        for bad in ("", index[:-15], index.replace("the-food-show", "foo-fighters"),
                    index.replace("lastmod", "date"), index.replace("urlset", "sitemapindex")):
            fetch.side_effect = [bad]
            assert run("--search", "foo")[0] == 6
        for bad in ("", page[:-10], page.replace("6:00", "6:01", 1), page.replace("Tuesday", "Friday"),
                    page.replace("foo-fighters", "other"), page.replace("rich-text-block", "missing")):
            fetch.side_effect = [index, bad]
            assert run(*query)[0] == 6
        fetch.side_effect = [index, cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, data = run(*query)
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(*query)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*query)[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture event index, notes, dates and failures")
    code, data = run("--search", "a")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["indexed"] >= len(data["results"]) > 0
        print("[PASS] live sitemap", data["meta"]["indexed"])
        slug = data["results"][0]["slug"]
        code, data = run("--event", slug)
        if code in (4, 5):
            print("[SKIP]", data["error"]["message"])
        elif code:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
        else:
            assert data["results"][0]["name"] and data["results"][0]["headline_date"]
            print("[PASS] live detail", slug)
