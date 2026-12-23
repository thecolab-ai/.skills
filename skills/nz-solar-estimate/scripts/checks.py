#!/usr/bin/env python3
"""Offline checks: the real CLI run against small trimmed source files."""
from __future__ import annotations

import io
import json
import pathlib
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import cli
import support

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def call(route, *argv: str) -> tuple[int, dict]:
    """Run a command with route(url) -> bytes in place of the network."""
    out = io.StringIO()
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    assert (code == 0) == ("error" not in data) and (code == 0 or data["results"] == []), data
    # The plain-text form must work, or fail, the same way.
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), \
            redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        assert cli.main(list(argv)) == code
    return code, data


def raises(error):
    def route(_url):
        raise error
    return route


def check_source_failures(*argv: str) -> None:
    """Blocked, missing, timed-out and web-page answers are errors, never an empty result."""
    fetch = support.nzfetch
    assert call(raises(fetch.Blocked("HTTP 403")), *argv)[0] == 4
    code, data = call(raises(fetch.RateLimited("HTTP 429", retry_after="60")), *argv)
    assert code == 4 and data["error"]["retry_after"] == "60"
    assert call(raises(fetch.FetchError("HTTP 404 from x")), *argv)[0] == 5
    assert call(raises(fetch.FetchError("network error: timed out")), *argv)[0] == 5
    assert call(lambda _: b"<html>maintenance</html>", *argv)[0] == 6
    assert call(lambda _: b"", *argv)[0] == 6


import urllib.parse

NELSON = ("--lat=-41.27", "--lon=173.28", "--kw", "5", "--tilt", "25")
LIVE_PROBES = [(["estimate", *NELSON, "--facing", "north"], 1), (["compare-facing", *NELSON], 5)]


def source(edit=None, seen=None):
    """PVGIS as captured for Nelson, echoing back the direction it was asked for."""
    def route(url: str) -> bytes:
        asked = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if seen is not None:
            seen.append(asked)
        data = json.loads((FIXTURES / "pvgis-nelson.json").read_text(encoding="utf-8"))
        data["inputs"]["mounting_system"]["fixed"]["azimuth"]["value"] = -179 if abs(float(asked["aspect"])) == 180 else float(asked["aspect"])
        if edit:
            edit(data)
        return json.dumps(data).encode()
    return route


def run() -> None:
    seen: list = []
    code, data = call(source(seen=seen), "estimate", *NELSON, "--facing", "north")
    row = data["results"][0]
    assert code == 0 and (row["kwh_a_year"], row["worst_month"], row["worst_month_kwh"]) == (7215, "June", 341), row
    assert abs(float(seen[0]["aspect"])) == 180, "PVGIS counts from south: north is 180, not 0"
    assert data["meta"]["assumptions"]["system_loss_percent"] == 14 and data["meta"]["assumptions"]["weather_years"] == "2005-2023"
    assert "trees" in data["meta"]["note"] and not any("saving" in key or "nzd" in key for key in row)
    for facing, aspect in (("east", -90), ("west", 90), ("south", 0), ("north-east", -135), ("north-west", 135)):
        seen.clear()
        assert call(source(seen=seen), "estimate", *NELSON, "--facing", facing)[0] == 0
        assert float(seen[0]["aspect"]) == aspect, (facing, seen[0]["aspect"])
    print("[PASS] New Zealand directions reach PVGIS the right way round")

    code, data = call(source(), "monthly", *NELSON, "--bearing", "0")
    assert len(data["results"]) == 12 and data["results"][0]["month"] == "January" and data["meta"]["kwh_a_year"] == 7215
    seen.clear()
    code, data = call(source(seen=seen), "compare-facing", *NELSON)
    assert [r["percent_of_north"] for r in data["results"]] == [100] * 5 and len(seen) == 10, "five requests for each of the two output forms"
    print("[PASS] monthly rows and the five-way comparison")

    refused = raises(AssertionError("must not reach the network"))
    for bad in (("--lat=41.27", "--lon=173.28", "--kw", "5", "--tilt", "25", "--facing", "north"),
                ("--lat=-33.87", "--lon=151.2", "--kw", "5", "--tilt", "25", "--facing", "north"),
                ("--lat=nan", "--lon=173.28", "--kw", "5", "--tilt", "25", "--facing", "north"),
                ("--lat=-41.27", "--lon=173.28", "--kw", "0", "--tilt", "25", "--facing", "north"),
                (*NELSON,), (*NELSON, "--facing", "up")):
        assert call(refused, "estimate", *bad)[0] == 2, bad
    assert call(raises(support.nzfetch.FetchError("HTTP 400 from x")), "estimate", *NELSON, "--facing", "north")[0] == 2, "a point over the sea"
    print("[PASS] places outside New Zealand and bad sizes are refused")

    def change(*path, value):
        def edit(data):
            node = data
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
        return source(edit)

    ask = ("estimate", *NELSON, "--facing", "north")
    assert call(change("inputs", "mounting_system", "fixed", "azimuth", "value", value=0), *ask)[0] == 6, "modelled facing south"
    assert call(change("inputs", "pv_module", "peak_power", value=1), *ask)[0] == 6
    assert call(change("outputs", "totals", "fixed", "E_y", value=9000), *ask)[0] == 6
    assert call(change("outputs", "monthly", "fixed", value=[]), *ask)[0] == 6
    assert call(change("meta", "outputs", "totals", "variables", "E_y", "units", value="MWh/y"), *ask)[0] == 6
    assert call(change("outputs", value={}), *ask)[0] == 6
    check_source_failures(*ask)
    refused = support.nzfetch.FetchError("HTTP 400 from x")
    refused.status, refused.asked_to_wait = 400, True
    code, data = call(raises(refused), *ask)
    assert code == 5 and "sea" not in data["error"]["message"], data  # a rate limit is not a bad location
    for page, said in (("temporary-unavailability-services_en", True), ("temporary-unavailability-services-archive_en", False), ("new-pvgis_en", False)):  # only its notice is an outage
        moved = support.nzfetch.FetchError("outbound URL host is not in the declared allowlist: 'joint-research-centre.ec.europa.eu'")
        moved.refused_redirect = f"https://joint-research-centre.ec.europa.eu/{page}"
        code, data = call(raises(moved), *ask)
        message = data["error"]["message"]
        assert code == 5 and ("temporarily unavailable" in message, "allowlist" in message) == (said, not said), message
    print("[PASS] an answer for different inputs, or in another shape, is an error")


if __name__ == "__main__":
    run()
