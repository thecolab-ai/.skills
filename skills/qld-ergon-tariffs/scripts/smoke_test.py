#!/usr/bin/env python3
"""Exercise tariff structure with synthetic prices before checking the live tables."""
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
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def table(header, rows):
    title = "Rates from 1 July 2026. All prices include GST.<h3>Current rates from 1 July 2026</h3>"
    body = "".join("<tr><td>" + "</td><td>".join(row) + "</td></tr>" for row in rows)
    return title + "<table><tr><th>" + "</th><th>".join(header) + "</th></tr>" + body + "</table>"


def page():
    s = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    meter = "Smart meter required."
    demand = meter + " Peak demand charge - $0.123/kW per day highest 30-minute usage during 4–9pm over the month"
    bands = s["bands"]
    primary = []
    for name, kind, condition, rates in [
        ("11", "Flat rate", "", ["All day $0.222/kWh"]),
        ("12D", "Time of use", meter, [bands[0], bands[1].replace("/kWh", ""), bands[2]]),
        ("Solar Soaker (12E)", "Time of use", meter, bands),
        ("Solar Sharer (12F)", "Time of use", meter, s["sharer"] + bands[1:]),
        ("14C", "Time of use demand", demand, bands),
    ]:
        primary.append([name, kind, condition, "".join(f"<p>{r}</p>" for r in rates), "$1.234/day"])
    economy = [[name, f"At least {hours} hours/day (switch off times vary)", "", "$0.123/kWh"]
               for name, hours in (("31", 8), ("33", 16))]
    return (table(s["primary"], primary) + "<h3>Previous rates from 1 July 2025</h3><table></table>"
            + table(s["economy"], economy) + "</html>")


def fixtures():
    with patch.object(cli.nzfetch, "fetch_text") as fetch, patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 31)
        assert run("--tariff", "BAD")[0] == 2
        fetch.assert_not_called()
        source = page()
        fetch.return_value = source
        code, data = run()
        assert not code and len(data["results"]) == data["meta"]["total"] == 7
        assert data["results"][1]["warning"] and len(data["results"][3]["usage_rates"]) == 5
        assert data["results"][4]["demand_aud_per_kw_per_day"] == "0.123"
        assert run("--tariff", "33")[1]["results"][0]["power_access"].startswith("At least 16")
        for date in ("1 July 2025", "1 July 2027", "29 February 2024"):
            fetch.return_value = source.replace("1 July 2026", date)
            code, result = run()
            assert not code and "warning" in result["meta"]
        fetch.return_value = source.replace("24kWh", "30kWh").replace("30-minute", "15-minute").replace(
            "charge -", "fee -").replace("33</td>", "35</td>")
        code, result = run()
        assert not code and "30kWh" in result["results"][3]["usage_rates"][0]
        assert "15-minute" in result["results"][4]["demand_basis"]
        assert run("--tariff", "35")[0] == 0 and run("--tariff", "33")[0] == 2
        for odd in (source.replace("11am–2pm", "noon"), source.replace("24kWh", ""),
                    source.replace("24kWh", "30kWh", 1), source.replace("charge - $", "charge - ")):
            fetch.return_value = odd
            code, result = run()
            assert not code and result["meta"]["partial"] and len(result["results"]) == 6
            assert run("--tariff", "31")[0] == 0
        for bad in ("", source[:-10],
                    source.replace("Current rates", "Previous rates", 1), source.replace("Service fee", "Other"),
                    source.replace("33</td>", "31</td>"),
                    source.replace("</html>", '<a rel="next"></html>'),
                    source.replace("</html>", "<link rel='next' href='?page=2'></html>"),
                    source.replace("</html>", '<a href="?page=2">Next</a></html>')):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture time bands, demand, dates, fees and failures")
    code, data = run()
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all(r["usage_rates"] for r in data["results"])
    print("[PASS] live tariffs", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
