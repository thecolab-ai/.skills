#!/usr/bin/env python3
"""Deterministic repository contract test plus offline --limit and store-coordinate checks."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402


def store(name, coord):
    # Synthetic card in the store-grid markup parse_stores reads (live capture was HTTP 403).
    return (
        f'<div class="col-12 col-xl-3 col-lg-4 col-sm-6 mb-4 stores " data-coord="[{coord}]">'
        f'<h3 class="store-name">{name}</h3><h4 class="card-subtitle">1 Example St, Auckland</h4></div>'
    )


STORES_HTML = "".join(
    store(name, coord)
    for name, coord in (
        ("Valid", "-36.85, 174.76"),
        ("Zero", "0, 0"),
        ("NotANumber", "NaN, 174.76"),
        ("Infinite", "-36.85, Infinity"),
        ("Garbage", "abc, def"),
        ("Empty", ""),
    )
) + "</div></div></div><footer></footer>"


def run_stores():
    out, err = io.StringIO(), io.StringIO()
    with patch.object(sys, "argv", ["cli.py", "stores", "--json"]), \
            patch.object(cli.nzfetch, "fetch_bytes", lambda url, **_kw: (STORES_HTML.encode(), "text/html", url)), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            cli.main()
            code = 0
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


# Synthetic pages for the --limit checks, in the markup the unchanged parsers read (live capture was HTTP 403).
SEARCH_HTML = "".join(
    f'<div><a data-product-code="SYN00{n}" href="/product/SYN00{n}"><span>Synthetic SSD {n}</span></a>'
    f'<span class="full-price">$1{n}9.95</span></div>'
    for n in (1, 2, 3)
)
LIMIT_STORES_HTML = "".join(
    f'<div class="col-12 col-xl-3 col-lg-4 col-sm-6 mb-4 stores " data-coord="[-36.8{n}, 174.7{n}]">'
    f'<h3 class="store-name">Store {n}</h3><h4 class="card-subtitle">{n} Example St, Auckland</h4></div>'
    for n in (1, 2, 3)
) + "</div></div></div><footer></footer>"


def run_cli(argv, body):
    fetched = []

    def fake_fetch_bytes(url, **_kw):
        fetched.append(url)
        return body.encode(), "text/html", url

    out, err = io.StringIO(), io.StringIO()
    with patch.object(sys, "argv", ["cli.py", *argv]), patch.object(cli.nzfetch, "fetch_bytes", fake_fetch_bytes), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            cli.main()
            code = 0
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue(), fetched


def limit_checks():
    for argv, body, key in ((["search", "ssd"], SEARCH_HTML, "products"), (["stores"], LIMIT_STORES_HTML, "stores")):
        for bad in ("0", "-1"):
            code, _out, err, fetched = run_cli([*argv, "--limit", bad, "--json"], body)
            assert code == 2 and not fetched and "must be 1 or more" in err, (argv, bad, code, fetched)
            assert "Traceback" not in err
        for limit in (1, 2):
            code, out, _err, _ = run_cli([*argv, "--limit", str(limit), "--json"], body)
            assert code == 0 and len(json.loads(out)[key]) == limit, (argv, limit, code)
    print("[PASS] search and stores reject --limit below 1 before fetching")


def store_coordinate_checks():
    code, out, err = run_stores()
    assert code == 0 and "Traceback" not in err, (code, err)
    payload = json.loads(out, parse_constant=lambda name: (_ for _ in ()).throw(ValueError(name)))
    coords = {s["name"]: (s["latitude"], s["longitude"]) for s in payload["stores"]}
    assert coords == {
        "Valid": (-36.85, 174.76),
        "Zero": (0.0, 0.0),
        "NotANumber": (None, 174.76),
        "Infinite": (-36.85, None),
        "Garbage": (None, None),
        "Empty": (None, None),
    }, coords
    print("[PASS] store coordinates: finite values kept, NaN/Infinity/garbage become null in strict JSON")


if __name__ == "__main__":
    limit_checks()
    store_coordinate_checks()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
