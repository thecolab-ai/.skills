#!/usr/bin/env python3
"""Check tariff structure and conditions using synthetic rates."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def table(rows):
    return "<table>" + "".join("<tr><td>" + "</td><td>".join(row) + "</td></tr>" for row in rows) + "</table>"


def page(group):
    s = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    period = "Valid from 1 July 2026 to 30 June 2027."
    if group == "residential":
        notes = ["164 kWh averaged over the billing period then standard business tariff",
                 "smart meter", "prepayment meter", "commercial tariff"]
    else:
        notes = ["less than 500 MWh", "less than 160 MWh smart meter", "500-750 MWh", "ACNC " + period]
    body = "<main>" + period
    for i, name in enumerate(cli.PLANS[group]):
        if i == 3 and group == "business":
            body += "High voltage $11.55 (including GST) per day Standard Business or Large Use Business "
        usage = [s["usage"]]
        if i == 1:
            usage = [[s["usage"][0] + " – " + label, *s["usage"][1:]]
                     for label in ("9am-3pm daily", "all other times")]
        daily = s["dash"] if group == "residential" and i >= 2 else s["daily"]
        body += name + " " + notes[i] + table([s["headers"], *usage, daily])
    return (body + "Solar feed-in tariffs" + table(s["solar"])
            + "<h2>Service charges</h2><table></table></main></html>")


def fixtures():
    with patch.object(cli.nzfetch, "fetch_text") as fetch, patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 31)
        assert run("bad")[0] == 2
        fetch.assert_not_called()
        for group in cli.PLANS:
            source = page(group)
            fetch.return_value = source
            code, data = run(group)
            rows = data["results"]
            assert not code and rows[0]["rates"][0]["inc_gst"] == "11.0000"
            assert len(rows[1]["rates"]) == 3 and rows[-1]["rates"][1]["cents_per_kwh"] == "4.00"
            if group == "residential":
                assert rows[2]["rates"][-1]["inc_gst"] is None
            else:
                assert "11.55" in rows[3]["condition"] and rows[4]["valid_to"] == "2027-06-30"
            for bad in ("", source[:-10], source.replace("inc GST", "ex GST", 1),
                        source.replace("smart meter", "meter"), source.replace("2027", "2025"),
                        source.replace("9am-3pm", "9am-4pm"), source.replace("10.0000", "", 1),
                        source.replace("<main>", '<main><a rel="next">'), source.replace("Super FiT", "Other")):
                fetch.return_value = bad
                assert run(group)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("business")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("residential")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("residential")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture rates, conditions, dates and failures")
    code, data = run("residential")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == 5 and data["meta"]["latest_data"]
    print("[PASS] live residential tariffs", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
