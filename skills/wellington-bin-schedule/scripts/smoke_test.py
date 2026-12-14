#!/usr/bin/env python3
"""Fixture and live smoke test for wellington-bin-schedule."""
import importlib.util
import io
import json
import subprocess
import sys
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

STREET_ID = "6317"
STREET_NAME = "Awa Road, Karaka Bays"
CLI = Path(__file__).resolve().with_name("cli.py")

spec = importlib.util.spec_from_file_location("wellington_bins_cli", CLI)
cli = importlib.util.module_from_spec(spec)
assert spec and spec.loader is not None
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)

# 1. Valid HTML fixture with HTML entities in <h3> and put-out time
with mock.patch.object(
    cli,
    "fetch_text",
    return_value="""
    <h3>St Mary&#39;s Road &amp; Bays</h3>
    <div class="collection-date">Friday, 31 July</div>
    out before <span>8:00&nbsp;am</span>
    <i class="recycling-icon-rubbish"></i><i class="recycling-icon-glass"></i>
    """,
):
    fixture = cli.get_collection(STREET_ID, STREET_NAME)
assert fixture["collection_day"] == "Friday" and set(fixture["next_dates"]) == {"rubbish", "recycling"}
assert fixture["street_name"] == "St Mary's Road & Bays", f"HTML entity not unescaped: {fixture['street_name']!r}"
assert fixture["put_out_time"] == "before 8:00 am", f"put_out_time entity not cleaned: {fixture['put_out_time']!r}"
print("[PASS] fixture WCC collection HTML parsing and entity unescaping")

# 2. Icon class drift (date present but neither icon class found) must fail closed with exit 6
with mock.patch.object(
    cli,
    "fetch_text",
    return_value='<h3 class="t">Awa Road</h3><div class="collection-date">Friday, 31 July</div>',
):
    err_buf = io.StringIO()
    with redirect_stderr(err_buf):
        rc = cli.main(["--street-id", STREET_ID, "--json"])
    assert rc == 6, f"expected exit 6 on icon drift, got {rc}: {err_buf.getvalue()}"
print("[PASS] fixture icon-class drift fails closed with exit 6")

# 3. Unvalidated --street-id must exit 2 before any fetch
for bad_id in ("../evil", "0", "-5", "abc", "6317&x=1"):
    proc = subprocess.run(
        [sys.executable, str(CLI), "--street-id", bad_id, "--json"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert proc.returncode == 2, f"expected exit 2 for --street-id {bad_id!r}, got {proc.returncode}"
print("[PASS] fixture invalid --street-id rejected with exit 2 before fetch")

# 4. allowed_hosts enforced and Blocked maps to exit 4
assert hasattr(cli, "ALLOWED_HOSTS") and "wellington.govt.nz" in cli.ALLOWED_HOSTS
with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=cli.nzfetch.Blocked("waf blocked")) as m_fetch:
    err_buf = io.StringIO()
    with redirect_stderr(err_buf):
        rc = cli.main(["--street-id", STREET_ID, "--json"])
    assert rc == 4, f"expected exit 4 on Blocked, got {rc}"
    assert m_fetch.call_args.kwargs.get("allowed_hosts") == cli.ALLOWED_HOSTS
print("[PASS] fixture allowed_hosts enforced and Blocked exits 4")

try:
    result = subprocess.run(
        [sys.executable, str(CLI), "--street-id", STREET_ID, "--json"],
        capture_output=True,
        text=True,
        timeout=30,
    )
except subprocess.TimeoutExpired:
    print("[SKIP] live WCC schedule timed out after 30s")
    sys.exit(0)

if result.returncode in {4, 5}:
    print(f"[SKIP] live WCC schedule unavailable/blocked: {result.stderr.strip()[:180]}")
    sys.exit(0)

if result.returncode != 0:
    combined = f"{result.stdout}\n{result.stderr}".lower()
    if any(m in combined for m in ("network error", "upstream unavailable", "blocked", "timed out", "http 403", "http 429", "http 5")):
        print(f"[SKIP] live WCC schedule unavailable: {result.stderr.strip()[:180]}")
        sys.exit(0)
    print(f"[FAIL] live non-zero exit ({result.returncode})")
    print(result.stderr)
    sys.exit(1)

data = json.loads(result.stdout)

assert data.get("street_id") == STREET_ID, f"wrong street_id: {data}"
assert data.get("next_dates"), f"no next_dates in response: {data}"
assert data.get("collection_day"), f"no collection_day: {data}"
assert data.get("put_out_time"), f"no put_out_time: {data}"
assert "rubbish" in data["next_dates"] or "recycling" in data["next_dates"], \
    f"expected at least one collection stream: {data}"

print(f"[PASS] live street={data['street_name']} next={data['next_dates']} day={data['collection_day']} time={data['put_out_time']}")
