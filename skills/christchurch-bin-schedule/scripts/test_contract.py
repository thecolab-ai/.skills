#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for christchurch-bin-schedule."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("chch_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_runtime_error(fn, label: str) -> None:
    try:
        fn()
    except RuntimeError:
        return
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"{label}: expected RuntimeError, got {type(exc).__name__}: {exc}") from exc
    raise AssertionError(f"{label}: expected RuntimeError, but call succeeded")


def fixture_checks() -> None:
    suggest_raw = json.loads((FIXTURES / "address-suggest.json").read_text(encoding="utf-8"))
    prop_raw = json.loads((FIXTURES / "get-property.json").read_text(encoding="utf-8"))

    # 1. Pacific/Auckland timezone: at 2026-12-14T20:00:00Z, it is already 2026-12-15 09:00 NZDT,
    #    so 2026-12-14 (yesterday in NZ) must be excluded, while 2026-12-15 (boolean out_of_date=False)
    #    and 2026-12-22 (string out_of_date="False") must both be kept.
    nz_morning_utc = datetime(2026, 12, 14, 20, 0, 0, tzinfo=timezone.utc)
    assert cli.auckland_today(now=nz_morning_utc).isoformat() == "2026-12-15"

    with patch.object(cli, "fetch_json", return_value=prop_raw), \
         patch.object(cli, "auckland_today", return_value=cli.auckland_today(now=nz_morning_utc)):
        sched = cli.get_collection(86089, address="53 Hereford Street, Christchurch Central")
    dates = [(c["material"], c["date"]) for c in sched["collections"]]
    assert dates == [("Recycle", "2026-12-15"), ("Organic", "2026-12-22")], f"unexpected collections: {dates!r}"
    assert "address=53%20Hereford%20Street" in sched["url"], f"missing address in url: {sched['url']!r}"

    # 2. End-to-end CLI with address search populates result["url"] with the matched address
    responses = iter([suggest_raw, prop_raw])
    out = io.StringIO()
    with patch.object(cli, "fetch_json", side_effect=lambda *a, **kw: next(responses)), \
         patch.object(cli, "auckland_today", return_value=cli.auckland_today(now=nz_morning_utc)), \
         contextlib.redirect_stdout(out):
        code = cli.main(["53 Hereford Street", "--json"])
    assert code == 0
    payload = json.loads(out.getvalue())
    assert payload["address"] == "53 Hereford Street, Christchurch Central"
    assert "53%20Hereford%20Street" in payload["url"], payload["url"]

    # 3. Schema drift must fail closed (never silent empty success or uncaught KeyError/AttributeError)
    for bad in ([], None, {"unexpected": True}, {"bins": {"routes": "bad", "collections": []}}):
        with patch.object(cli, "fetch_json", return_value=bad):
            assert_runtime_error(lambda: cli.get_collection(86089), f"get_collection bad payload {bad!r}")

    for bad_suggest in ({"unexpected": True}, ["not-a-dict"], [{}]):
        with patch.object(cli, "fetch_json", return_value=bad_suggest):
            assert_runtime_error(lambda: cli.find_rating_unit_id("53 Hereford"), f"find_rating_unit_id bad {bad_suggest!r}")

    # Valid empty address-suggest list [] still returns None (no match)
    with patch.object(cli, "fetch_json", return_value=[]):
        assert cli.find_rating_unit_id("zzzznotarealstreet") is None

    # 4. fetch_json must pass allowed_hosts to nzfetch.fetch_json
    seen: list[dict] = []

    def fake_nzfetch_json(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return []

    with patch.object(cli.nzfetch, "fetch_json", side_effect=fake_nzfetch_json):
        cli.fetch_json(cli.ADDRESS_SUGGEST_URL)
    assert len(seen) == 1
    assert set(seen[0].get("allowed_hosts") or ()) == {"ccc.govt.nz", "opendata.ccc.govt.nz"}


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
