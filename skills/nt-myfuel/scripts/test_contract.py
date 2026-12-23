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
    with patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=failure), redirect_stdout(io.StringIO()) as out:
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
    for field, value in (("Price", 0), ("Price", "123"), ("isAvailable", 1), ("OutletId", 2), ("FuelCode", "DL")):
        changed = sample()
        changed["FuelOutlet"][0]["AvailableFuels"][0][field] = value
        invoke(source=page(changed), code=6)
    for field, value in (("FuelOutletId", 2), ("IsActive", False), ("AvailableFuels", []), ("RegionId", 2)):
        changed = sample()
        changed["FuelOutlet"][0][field] = value
        invoke(source=page(changed), code=6)
    html = page(sample())
    for bad in ("", html[:-10], html.replace("AvailableFuels", "Other"), html.replace("ALL", "P95"), html + html):
        invoke(source=bad, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
