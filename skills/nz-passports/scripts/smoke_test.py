#!/usr/bin/env python3
"""Exercise the published page layouts with synthetic prices and conditions."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/times.html").read_text(encoding="utf-8")


def document(topic, body):
    head = SAMPLE.split("<h1>")[0]
    tail = SAMPLE.split("<!-- Asset Contents End -->")[1]
    return (head + "<h1>" + cli.TITLES[topic] + "</h1><!-- Asset Contents Start -->"
            + body + "<!-- Asset Contents End -->" + tail)


def fee_sample():
    body = ""
    for channel, currency in cli.CHANNELS.items():
        symbol = "£" if currency == "GBP" else "$"
        body += f'<button class="accordion__heading-button">{channel}</button><div class="accordion-content">'
        if channel.startswith("After-hours"):
            body += "<p>Example weekday and weekend times</p>"
            services = ["Cost"]
        else:
            body += "<p>Example courier delivery</p><p>Example GST condition</p>"
            services = ["Standard passport", "Urgent passport"]
        for service in services:
            body += (f"<h4>{service}</h4><ul><li>Adult passport: {currency}{symbol}111.00</li>"
                     f"<li>Child passport: {currency}{symbol}99.00</li></ul>")
        body += "</div>"
    return document("fees", body)


def courier_sample():
    body = "<p>Sample online paper urgent standard price changes</p><table><tr>"
    body += "".join(f"<th>{v}</th>" for v in cli.HEADERS) + "</tr>"
    for n in range(9):
        body += f"<tr><td>Zone {n}</td><td>NZD$1.00</td><td>AUD$2.00</td><td>GBP£3.00</td></tr>"
    return document("courier", body + "</table>")


def invoke(topic):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([topic, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URLS.get(topic, cli.BASE)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    fees, courier = fee_sample(), courier_sample()
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_text") as fetch:
        clock.now.return_value = datetime(2026, 1, 10)
        assert invoke("unknown")[0] == 2 and not fetch.called
        for topic, sample, total in (("times", SAMPLE, 3), ("fees", fees, 11), ("courier", courier, 9)):
            fetch.return_value = sample
            code, result = invoke(topic)
            meta = result["meta"]
            assert not code and meta["total"] == len(result["results"]) == total
            assert meta["notices"] == ["Example office closure."] and meta["latest_data"] == "2026-01-03"
            assert meta["paging_complete"]
            rows = result["results"]
            if topic == "times":
                assert "51.2%" in rows[1]["text"] and "2 working days" in rows[2]["text"]
                assert "Factor B" in meta["conditions"]
            elif topic == "fees":
                assert "AUD$111" in rows[5]["adult"] and "GBP£99" in rows[-1]["child"]
            else:
                assert rows[-1]["uk"] == "GBP£3.00"
            for bad in ("", sample[:-12], sample * 2, sample.replace("2026-", "2999-"),
                        sample.replace("Notice", "Alert"), sample.replace("<html>", '<html><a rel="next">')):
                fetch.return_value = bad
                assert invoke(topic)[0] == 6
        for topic, bad in (("times", SAMPLE.replace("51.2", "151.2")), ("times", SAMPLE.replace("2026-", "2024-")),
                           ("fees", fees.replace("GST", "other")), ("fees", fees.replace("AUD", "NZD", 1)),
                           ("courier", courier.replace("Zone 7", "Zone 1")), ("courier", courier.replace("GBP", "AUD")),
                           ("courier", courier.replace("Delivery zone", "Other")),
                           ("courier", courier.replace("<td>Zone 4</td>", ""))):
            fetch.return_value = bad
            assert invoke(topic)[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, data = invoke("times")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: timeframes, notices, currencies, zones and errors")
    code, data = invoke("times")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["latest_data"] and data["meta"]["total"] == 3
    print("[PASS] live timeframes and weekly percentage")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
