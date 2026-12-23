#!/usr/bin/env python3
"""Exercise missing, incomplete and inconsistent AT price sections offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import card, fixture, section


def ferry_fixture():
    rules = ["Children under", "Children aged", "Seniors with", "Passengers who are travelling",
             "The SuperGold", "The SuperGold"]
    panels = []
    subtitle = "To or from Example"
    for name in [f"Test {i}" for i in range(16)] + ["Waiheke Island (Island Direct)", "Rakino Island", "Rangitoto Island"]:
        cards = ""
        if name == "Rakino Island":
            for label in cli.PASSENGERS[:3]:
                cards += card(label + " fares", "trip", ["One way", "Return", "10 trips", "Stanley Bay surcharge"])
        elif name != "Rangitoto Island":
            for label in cli.PASSENGERS:
                entries = ["Cash", "AT HOP"]
                if label == "Adult" and name.startswith("Test"):
                    entries.append("Contactless")
                cards += card(label + " fares", "payment_type", entries)
        notes = "Test fare cap. To or from Example."
        if cards:
            notes += " Contactless payments are accepted."
        panels.append(section(name, cards, notes, subtitle))
    return ('<html>Last updated <time datetime="2020-06-02">02/06/2020</time>' +
            "".join(f"<p>{rule} example</p>" for rule in rules) + "".join(panels) + "</html>")


def check(page, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    bus = fixture()
    ferry = ferry_fixture()
    check(None, 2, "car")
    check(None, 2, "bus-train", " ")
    check(bus, 2, "bus-train", "Absent")
    check(ferry, 2, "ferry", "Absent")
    data = check(bus, 0, "bus-train", "adult")
    meta = data["meta"]
    assert meta["listed"] == 8 and meta["total"] == 1 and meta["paging_complete"]
    assert meta["latest_data"] == "2020-06-02" and "unknown" in meta["warnings"][-1]
    row = data["results"][0]["tables"][0]["rows"][2]
    assert row == {"distance": "2 zones", "fare": "$3.20"}
    assert check(bus, 0, "bus-train", "child")["meta"]["total"] == 2
    assert check(ferry, 0, "ferry", "Example")["meta"]["total"] == 19
    assert "unknown" in check(ferry, 0, "ferry", "Island Direct")["results"][0]["warning"]
    assert "unknown" in check(ferry, 0, "ferry", "Rangitoto")["results"][0]["warning"]
    assert check(ferry, 0, "ferry", "Rakino")["results"][0]["tables"][0]["rows"][1]["trip"] == "Return"
    for bad in ("", bus[:-20], bus + bus, bus.replace("1 zone", "All", 1), bus.replace("$2.20", "POA", 1),
                bus.replace("Fare&quot;", "Cost&quot;", 1), bus.replace("Child (0 to 4)", "Youth"),
                bus.replace("2020", "2099"), bus.replace("02/06", "04/06"),
                bus.replace("</html>", '<a rel="next">Next</a></html>')):
        check(bad, 6, "bus-train")
    for bad in (ferry.replace("Test 1<", "Test 2<"), ferry.replace("Seniors with", "Senior"),
                ferry.replace("To or from Example", "To or from Elsewhere", 1),
                ferry.replace("Contactless&quot;", "Test&quot;", 1), ferry.replace("One way", "Return"),
                ferry[:ferry.rindex("<at-accordion-section>")] + "</html>"):
        check(bad, 6, "ferry")
    check(cli.nzfetch.Blocked("403"), 4, "ferry")
    check(cli.nzfetch.FetchError("timeout"), 5, "bus-train")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4, "ferry")["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["fare tables", "dates", "conditions", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
