#!/usr/bin/env python3
import datetime as dt
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


class _LiveSkip(Exception):
    pass


def _load_cli():
    spec = importlib.util.spec_from_file_location("first_table_cli", CLI)
    assert spec is not None and spec.loader is not None
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    return cli


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=90,
    )


def is_outage_or_block(result: subprocess.CompletedProcess) -> bool:
    if result.returncode in (4, 5):
        return True
    err = result.stderr.lower()
    return any(
        marker in err
        for marker in (
            "network error",
            "blocked",
            "rate-limited",
            "rate limited",
            "timed out",
            "unavailable after",
            "http 429",
            "http 500",
            "http 502",
            "http 503",
            "http 504",
        )
    )


def test(name: str, fn) -> bool:
    try:
        ok = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}")
        return ok
    except Exception as e:
        print(f"[FAIL] {name}")
        print(f"  error: {e}")
        return False


def live_test(name: str, fn) -> str:
    try:
        ok = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] live {name}")
        return status
    except _LiveSkip as e:
        print(f"[SKIP] live {name}: {e}")
        return "SKIP"
    except subprocess.TimeoutExpired:
        print(f"[SKIP] live {name}: timed out")
        return "SKIP"
    except Exception as e:
        print(f"[FAIL] live {name}")
        print(f"  error: {e}")
        return "FAIL"


cli = _load_cli()
fixture_results: list[bool] = []
live_results: list[str] = []
_search_id = 1142


def test_fixture_restaurant() -> bool:
    row = cli.flatten_restaurant({
        "id": 7, "title": "Example Eatery", "slug": "/example-eatery",
        "region": {"id": 1, "menuTitle": "Auckland"},
        "cuisines": {"edges": [{"node": {"title": "Pacific"}}]},
        "tags": {"nodes": [{"id": 2, "title": "Waterfront", "category": "feature"}]},
    })
    return row["id"] == 7 and row["cuisines"] == ["Pacific"] and row["region"] == "Auckland"


fixture_results.append(test("fixture GraphQL restaurant normalization", test_fixture_restaurant))


def test_fixture_next_data_quot_and_attrs() -> bool:
    doc_quot = (
        '<html><body><script id="__NEXT_DATA__" type="application/json">'
        '{"props":{"pageProps":{"page":{"className":"City","id":1,"title":"Bob &quot;Chef&quot; &amp; Co"}}}}'
        "</script></body></html>"
    )
    doc_spaced = (
        "<html><body><script type = 'application/json' id = '__NEXT_DATA__'>"
        '{"props":{"pageProps":{"page":{"className":"City","id":2,"title":"Wellington"}}}}'
        "</script></body></html>"
    )
    with mock.patch.object(cli, "http_json_or_text", return_value=(None, doc_quot, 200)):
        d1 = cli.next_data("https://www.firsttable.co.nz/auckland")
    with mock.patch.object(cli, "http_json_or_text", return_value=(None, doc_spaced, 200)):
        d2 = cli.next_data("https://www.firsttable.co.nz/wellington")
    return (
        d1["props"]["pageProps"]["page"]["title"] == "Bob &quot;Chef&quot; &amp; Co"
        and d2["props"]["pageProps"]["page"]["id"] == 2
    )


fixture_results.append(test("fixture __NEXT_DATA__ with &quot; and spaced attributes", test_fixture_next_data_quot_and_attrs))


def test_fixture_non_finite_rejected() -> bool:
    doc_nan = (
        '<html><body><script id="__NEXT_DATA__" type="application/json">'
        '{"props":{"pageProps":{"page":{"id":1,"rating":NaN}}}}'
        "</script></body></html>"
    )
    with mock.patch.object(cli, "http_json_or_text", return_value=(None, doc_nan, 200)):
        try:
            with mock.patch("sys.stderr", io.StringIO()):
                cli.next_data("https://www.firsttable.co.nz/auckland")
            return False
        except SystemExit as exc:
            return exc.code == 6


fixture_results.append(test("fixture __NEXT_DATA__ rejects non-finite constants", test_fixture_non_finite_rejected))


def test_fixture_availability_validation_and_limit() -> bool:
    bad_id = run(["availability", "not-an-id", "--json"])
    if bad_id.returncode != 2 or "Traceback" in bad_id.stderr:
        return False
    bad_limit = run(["availability", "1142", "--limit", "0", "--json"])
    if bad_limit.returncode != 2 or "Traceback" in bad_limit.stderr:
        return False
    fake_items = [{
        "restaurantId": 1142,
        "available": True,
        "dataStatus": "LIVE",
        "syncStatus": "COMPLETE",
        "syncTime": "2026-05-25T00:00:00Z",
        "syncExpires": "2026-05-25T01:00:00Z",
        "availableTimes": [
            {"date": "2026-05-25", "time": f"17:{i:02d}", "session": "dinner", "available": True, "deal": "50% off"}
            for i in range(4)
        ],
    }]
    with mock.patch.object(cli, "fetch_availability", return_value=(fake_items, False)):
        buf = io.StringIO()
        args = type("Args", (), {
            "ids": ["1142"], "date": "2026-05-25", "people": 2,
            "available_only": False, "limit": 2, "json": True,
            "no_refresh": True, "max_wait": 1.0, "poll_interval": 1.0,
        })()
        with mock.patch("sys.stdout", buf):
            cli.cmd_availability(args)
    payload = json.loads(buf.getvalue())
    return len(payload["results"][0]["slots"]) == 2


fixture_results.append(test("fixture availability validates IDs and honors --limit in JSON", test_fixture_availability_validation_and_limit))


def test_fixture_cities_fail_closed() -> bool:
    empty_home = (
        '<html><body><script id="__NEXT_DATA__" type="application/json">'
        '{"props":{"pageProps":{"page":{"className":"Home"}}}}'
        "</script></body></html>"
    )
    for doc in (empty_home, "", "<html><body>502 Bad Gateway</body></html>"):
        with mock.patch.object(cli, "http_json_or_text", return_value=(None, doc, 200)):
            buf = io.StringIO()
            try:
                with mock.patch("sys.stdout", buf), mock.patch("sys.stderr", io.StringIO()):
                    cli.cmd_cities(type("Args", (), {"json": True})())
                return False
            except SystemExit as exc:
                if exc.code != 6 or buf.getvalue():
                    return False
    return True


fixture_results.append(test("fixture cities fails closed with exit 6 on empty/error HTML", test_fixture_cities_fail_closed))


def test_help() -> bool:
    result = run(["--help"])
    if result.returncode != 0:
        print(result.stderr[:300])
    return result.returncode == 0 and "First Table NZ" in result.stdout


fixture_results.append(test("--help exits 0", test_help))


def test_city() -> bool:
    result = run(["city", "auckland", "--json"])
    if result.returncode != 0:
        if is_outage_or_block(result):
            raise _LiveSkip(result.stderr.strip()[:200])
        print(f"  stderr: {result.stderr[:300]}")
        return False
    payload = json.loads(result.stdout)
    if payload.get("title") != "Auckland" or not payload.get("id"):
        print(f"  stdout: {result.stdout[:300]}")
        return False
    return isinstance(payload.get("subcities"), list) and isinstance(payload.get("tags"), list)


live_results.append(live_test("city auckland returns metadata/subcities/tags", test_city))


def test_search() -> bool:
    global _search_id
    result = run(["search", "sushi", "--city", "auckland", "--limit", "3", "--fetch-limit", "80", "--json"])
    if result.returncode != 0:
        if is_outage_or_block(result):
            raise _LiveSkip(result.stderr.strip()[:200])
        print(f"  stderr: {result.stderr[:300]}")
        return False
    payload = json.loads(result.stdout)
    restaurants = payload.get("restaurants")
    if not isinstance(restaurants, list) or len(restaurants) < 1:
        print(f"  stdout: {result.stdout[:300]}")
        return False
    first = restaurants[0]
    if not first.get("id") or not first.get("url"):
        print(f"  first: {first}")
        return False
    _search_id = int(first["id"])
    return True


live_results.append(live_test("search sushi returns restaurants[]", test_search))


def test_detail() -> bool:
    result = run(["detail", str(_search_id), "--json"])
    if result.returncode != 0:
        if is_outage_or_block(result):
            raise _LiveSkip(result.stderr.strip()[:200])
        print(f"  stderr: {result.stderr[:300]}")
        return False
    payload = json.loads(result.stdout)
    return bool(payload.get("id") == _search_id and payload.get("title") and payload.get("url"))


live_results.append(live_test("detail <id> returns restaurant fields", test_detail))


def test_availability() -> bool:
    date = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    result = run(["availability", str(_search_id), "--date", date, "--people", "2", "--limit", "2", "--json"])
    if result.returncode != 0:
        if is_outage_or_block(result):
            raise _LiveSkip(result.stderr.strip()[:200])
        print(f"  stderr: {result.stderr[:300]}")
        return False
    payload = json.loads(result.stdout)
    rows = payload.get("results")
    if payload.get("date") != date or not isinstance(rows, list):
        return False
    return all(len(row.get("slots") or []) <= 2 for row in rows)


live_results.append(live_test("availability <id> returns results[]", test_availability))

failures = fixture_results.count(False) + live_results.count("FAIL")
skips = live_results.count("SKIP")
if failures == 0:
    if skips == len(live_results):
        print(f"[SKIP] live smoke assertions skipped ({skips} outage/block skips)")
    else:
        print(f"[PASS] live smoke assertions completed ({skips} skip(s))")
    sys.exit(0)
else:
    print(f"{failures} test(s) failed ({skips} skip(s)).")
    sys.exit(1)
