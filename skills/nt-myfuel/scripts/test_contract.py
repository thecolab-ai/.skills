#!/usr/bin/env python3
"""Offline price, availability, map completeness and failure checks."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import SKILL, fixture, page, sample


def invoke(*args, source=None, failure=None, code=0):
    body = page(sample()) if source is None else source
    with patch.object(cli, "fetch_text", return_value=body, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke("--suburb", "test town", "--fuel", "u91")
    assert data["meta"]["map_outlets"] == 9 and data["meta"]["returned_outlets"] == 1
    assert data["meta"]["price_date"] is None and data["meta"]["returned_fuels"] == 1
    assert data["results"][0]["postcode"] == "0800"
    assert invoke("--outlet", "SHOP", "--postcode", "0800")["meta"]["returned_fuels"] == 2
    for args in (("--fuel", "U95"), ("--fuel", "P95"), ("--postcode", "800"), ("--suburb", "test"),
                 ("--outlet", " "), ("--outlet", "nonexistent"), ("--page", "2")):
        invoke(*args, code=2)
    border = sample()
    border["FuelOutlet"][1]["IsActive"] = False
    border["FuelOutlet"][0].update(OutletState="QLD", Postcode="4825")
    border["FuelOutlet"][0]["AvailableFuels"][0]["Price"] = 195.15
    active = invoke(source=page(border))
    assert len(active["results"]) == 8 and active["meta"]["inactive_outlets"] == 1
    assert active["results"][0]["state"] == "QLD"
    assert active["results"][0]["fuels"][0]["price_cents_per_litre"] == 195.15
    for price in (0, "123", -1, 123.456, None):
        changed = sample()
        fuel = changed["FuelOutlet"][0]["AvailableFuels"][0]
        if price is None:
            del fuel["Price"]
        else:
            fuel["Price"] = price
        data = invoke(source=page(changed))
        assert data["results"][0]["fuels"][0]["price_cents_per_litre"] is None
        assert data["meta"]["partial"] and data["meta"]["map_fuels"] == 2
        other = invoke("--postcode", "0870", source=page(changed))
        assert "Example Fuel & Shop" in other["meta"]["note"] and "U91" in other["meta"]["note"]
    for flag in (1, None, "false"):
        changed = sample()
        changed["FuelOutlet"][0]["AvailableFuels"][0]["isAvailable"] = flag
        result = invoke("--fuel", "U91", source=page(changed))
        fuel = result["results"][0]["fuels"][0]
        assert fuel["listed_available"] is None and fuel["price_cents_per_litre"] is None
        other = invoke("--postcode", "0870", source=page(changed))
        assert other["meta"]["partial"] and "U91" in other["meta"]["note"]
    changed = sample()
    changed["FuelOutlet"][0]["AvailableFuels"][0]["OutletId"] = 2
    changed["FuelOutlet"][1]["Address"] = None
    data = invoke(source=page(changed))
    assert len(data["meta"]["skipped"]) == 2 and data["meta"]["map_fuels"] == 1
    assert data["results"][0]["fuels"][0]["code"] == "DL"
    for field, value in (("FuelCode", "DL"),):
        changed = sample()
        changed["FuelOutlet"][0]["AvailableFuels"][0][field] = value
        invoke(source=page(changed), code=6)
    for field, value in (("FuelOutletId", 2), ("IsActive", None), ("AvailableFuels", []), ("RegionId", 2)):
        changed = sample()
        changed["FuelOutlet"][0][field] = value
        invoke(source=page(changed), code=6)
    html = page(sample())
    for bad in ("", html[:-10], html.replace("</html>", "<link rel='alternate next'></html>"), html.replace("AvailableFuels", "Other"), html.replace("ALL", "P95"), html + html):
        invoke(source=bad, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


def check_details():
    changed = sample()
    petrol, diesel = changed["FuelOutlet"][0]["AvailableFuels"]
    for entry in (petrol, diesel):
        entry.update(UnavailableCode="Out of Order", UnavailableEta="31/12/2026")
    data = invoke("--fuel", "Diēsel", source=page(changed))
    fuel, = data["results"][0]["fuels"]
    assert fuel["code"] == "DL" and fuel["price_cents_per_litre"] is None
    assert fuel["unavailable_reason"] == "Out of Order" and fuel["unavailable_eta"] == "31/12/2026"
    assert "out of date" in data["meta"]["note"]
    with patch.object(cli, "fetch_text", return_value=page(changed)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--fuel", "Diesel"]) == 0
    assert "Out of Order" in out.getvalue() and "31/12/2026" in out.getvalue() and "205.9" not in out.getvalue()
    petrol, = invoke("--fuel", "Unleaded–91", source=page(changed))["results"][0]["fuels"]
    assert "unavailable_reason" not in petrol and "unavailable_eta" not in petrol
    diesel.update(UnavailableCode=None, UnavailableEta="TBD")
    assert invoke("--fuel", "DL", source=page(changed))["results"][0]["fuels"][0]["unavailable_eta"] == "TBD"
    assert cli.fuel_code("Premium Diesel") == "PD" and cli.fuel_code("Low Aromatic Fuel") == "LAF"
    invoke("--fuel", "premium", code=2)
    swapped = sample()
    for option in swapped["FuelTypeList"]:
        if option["Value"] in ("PD", "DL"):
            option["Text"] = "Premium Diesel" if option["Value"] == "DL" else "Diesel"
    invoke("--fuel", "diesel", source=page(swapped), code=6)
    renamed = page(sample()).replace("Unleaded 91", "Regular Unleaded 91")
    assert invoke("--fuel", "U91", source=renamed)["results"][0]["fuels"][0]["fuel"] == "Regular Unleaded 91"
    invoke("--fuel", "Unleaded 91", source=renamed, code=6)
    changed["FuelOutlet"][1]["RegionId"] = None
    doc = invoke(source=page(changed))
    assert doc["meta"]["skipped_count"] == 1 and "Sample 2" in doc["meta"]["skipped"][0]
    assert len(doc["results"]) == 8 and doc["meta"]["partial"]
    changed["FuelOutlet"].pop()
    invoke(source=page(changed), code=6)


def check_empty():
    from contextlib import redirect_stderr
    changed = sample()
    invoke(source=page(dict(changed, FuelOutlet=[])), code=6)
    for target, code in ((cli.URL.replace(",", "%2C"), 0), (cli.URL.split("?")[0], 6),
                         (cli.URL.replace("ALL", "DL"), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                page(changed).encode(), "text/html", target)), redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == code
    changed["FuelOutlet"][0]["AvailableFuels"][0]["OutletId"] = 2
    for flags in (["--json"], []):
        with (patch.object(cli, "fetch_text", return_value=page(changed)),
              redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err):
            assert cli.main(['--fuel', 'U91'] + flags) == 6, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["error"]["code"] == 6
        else:
            assert err.getvalue()


if __name__ == "__main__":
    check_details()
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
