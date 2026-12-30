#!/usr/bin/env python3
"""Offline tests for the Trafco price tables."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import fixture, page
from contract_test import run_contract_test


def check():
    fixture()
    html = page()

    def invoke(code, *args, source=html):
        output = io.StringIO()
        with patch.object(cli, "fetch_text", side_effect=[source]), redirect_stdout(output):
            assert cli.main([*args, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["results"] == [] and data["error"]["code"] == code
        return data

    data = invoke(0, "--query", "Scaffold weekly")
    assert data["meta"]["returned"] == 1 and data["meta"]["effective_date"] is None
    assert data["results"][0]["rates"] == {"Price": "$107"}
    assert invoke(0, "--query", "scaffolding week")["results"] == data["results"]
    assert invoke(0, "--query", "portaloo monthly")["results"][0]["rates"]["Notes"].startswith("$180")
    assert invoke(0, "--query", "trūck km")["results"][0]["item"] == "Tip Truck"
    weekend = html.replace("month", "weekend")
    assert invoke(0, "--query", "portaloo weekend", source=weekend)["meta"]["returned"] == 1
    invoke(2, "--query", "portaloo week", source=weekend)
    for label, query in (("Battery Chain Saw", "battery chainsaw"), ("Caged Trailer - 8x5", "cage trailer 8 × 5"),
                         ("2.5 Ton Excavator", "2.5 tonne digger"), ("2.5 Ton Excavator", "2.5t digger")):
        row, = invoke(0, "--query", query, source=html.replace("Concrete Mixer", label))["results"]
        assert row["item"] == label and row["rates"]["Full Day"] == "$55"
    excavator = html.replace("Concrete Mixer", "2.5 Ton Excavator")
    for query in ("5t digger", "2 tonne excavator", "0.5 ton excavator"):
        invoke(2, "--query", query, source=excavator)
    assert invoke(0, "--query", "2.5 excav", source=excavator)["meta"]["returned"] == 1
    hours = ["Mon–Fri · 8am–4pm", "Sat · 9am–2pm", "Sun · 9am–1pm"]
    footer = "<h4>Hours</h4><div>" + "".join(f"<span>{h}</span>" for h in hours) + "</div>"
    with_hours = html.replace("</html>", footer + "</html>")
    assert invoke(0, source=with_hours)["meta"]["shop_hours"] == hours
    assert invoke(0, source=with_hours.replace("Sun", "Extra"))["meta"]["shop_hours"] is None
    text = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=with_hours), redirect_stdout(text):
        assert cli.main(["--query", "portaloo monthly"]) == 0
    assert "Shop hours | " + " | ".join(hours) in text.getvalue() and "$180 / month" in text.getvalue()
    odd = html.replace("<tr><td>Tip Truck", '<tr class="odd"><td>Tip Truck')
    assert invoke(0, source=odd)["meta"]["returned"] == 5
    meta = invoke(0, source=odd.replace("$90</td>", "bad</td>"))["meta"]
    assert meta["returned"] == 4 and meta["skipped_count"] == 1 and "Tip Truck" in meta["skipped"][0]
    invoke(2, "--query", "missing")
    invoke(2, "--query", "")
    invoke(2, "--period", "weekly")
    for bad in ("", html[:-10], html.replace("Full Day", "Weekend"), html.replace("NZD", "AUD"),
                html.replace("pc-site", "pc-missing", 1), '<a rel="next">Next</a>' + html,
                '<link REL = next href="?offset=12">' + html, "Valid until 1 May 2023 " + html):
        invoke(6, source=bad)
    for old, new in (("<td>$90</td>", ""), ("$90", "90"), ("Tip Truck", "Ti\ufffd")):
        bad = html.replace(old, new, 1)
        meta = invoke(0, source=bad)["meta"]
        assert meta["partial"] and meta["returned"] == 4 and meta["skipped_count"] == 1
        assert "Construction Equipment row 2" in meta["skipped"][0]
        invoke(6, "--query", "truck", source=bad)
    for error, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                        (cli.nzfetch.RateLimited("429", retry_after="5"), 4)):
        assert invoke(code, source=error)["error"].get("retry_after") == error.retry_after



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_redirects():
    url = cli.URL
    reply = (b"page", "text/html")
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, canonical)):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, url.removesuffix("/") + "/maintenance")), \
            TestCase().assertRaisesRegex(ValueError, "Redirect"):
        cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
