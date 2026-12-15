#!/usr/bin/env python3
"""Deterministic repository contract test plus offline store-coordinate checks."""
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
    store_coordinate_checks()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
