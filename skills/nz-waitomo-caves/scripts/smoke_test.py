#!/usr/bin/env python3
"""Test a trimmed price card, pricing terms and a live cave tour."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/glowworm.html").read_text()
TERMS = ("Prices include Goods and Services Tax. We accept all major credit cards. "
         "A credit card fee of 2% applies. Pricing Validity Price and tour times shown on our "
         "website are valid from 1st October 2026 until 30th September 2027 "
         "and are subject to change without notice.")
RATES = "Rates are in NZD and are valid from 1st October 2026 until 30th September 2027 and are inclusive of GST. "
CHILD = ("Child age is 4-14 years. Children under 4 are free and included in the booking. "
         "Family Pass covers two adults and two children. Additional children pay a reduced rate.")
TERMS += "".join(f"<p><strong>{name}</strong></p><p>{RATES}{CHILD}</p>"
                 for name in ("Waitomo Glowworm Caves", "Aranui Cave", "Ruakuri Cave")) + "</html>"


def invoke(kind="glowworm"):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([kind, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def replies(page=SAMPLE, terms=TERMS, kind="glowworm"):
    return [(page.encode(), "text/html", cli.BASE + cli.TOURS[kind][0] + "/"),
            (terms.encode(), "text/html", cli.TERMS)]


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli.nztime, "now") as now:
        now.return_value = datetime(2026, 12, 24)
        assert invoke("combo")[0] == 2 and not fetch.called
        fetch.side_effect = replies()
        code, data = invoke()
        assert not code and data["meta"]["valid_until"] == "2027-09-30"
        assert data["meta"]["total"] == 4 and data["meta"]["latest_data"] == "2026-10-01"
        assert [r["price_nzd"] for r in data["results"]] == [85, 39, 217, 31]
        assert data["results"][-1]["category"] == "Extra Child (Family Pass)"
        aranui = SAMPLE.replace("Waitomo <br>Glowworm Caves", "Aranui Cave").replace("31 Extra", "32 Extra")
        fetch.side_effect = replies(aranui, kind="aranui")
        assert invoke("aranui")[1]["results"][-1]["price_nzd"] == 32
        for index in (0, 1):
            pages = replies()
            pages[index] = (*pages[index][:2], cli.BASE + "/")
            fetch.side_effect = pages
            assert invoke()[0] == 6
        for bad in ("", SAMPLE.replace("Adult", "Youth").replace("Child", "Unknown").replace("Family", "Other"),
                    SAMPLE.replace("Prices", "Other"), SAMPLE.replace("comms2", "end"),
                    SAMPLE.replace("NZD", "AUD"), SAMPLE+'<a rel="next">'):
            fetch.side_effect = replies(page=bad)
            assert invoke()[0] == 6
        for bad in ("", TERMS + "<a rel=next>More</a>", TERMS.replace("2027", "2026"), TERMS.replace("Tax", "Fee")):
            fetch.side_effect = replies(terms=bad)
            assert invoke()[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke()
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: cave fares, pricing period and errors")
    code, data = invoke("ruakuri")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
    elif code:
        print(f"[FAIL] live: {data['error']['message']}")
        raise SystemExit(code)
    else:
        assert data["meta"]["card_fee"] and len(data["results"]) == 4
        print("[PASS] live Ruakuri price panel and terms")
