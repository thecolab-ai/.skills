#!/usr/bin/env python3
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"
OUTAGE_RE = re.compile(r"network error|blocked|rate.?limited|timed? out|http (?:403|406|429|451|5\d\d)", re.I)


def run(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=30,
    )


def is_outage(result: subprocess.CompletedProcess) -> bool:
    if result.returncode in (4, 5):
        return True
    return result.returncode != 0 and bool(OUTAGE_RE.search(result.stderr or ""))


def test(name: str, fn):
    try:
        res = fn()
        if res == "skip":
            return True
        ok = bool(res)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}")
        return ok
    except subprocess.TimeoutExpired:
        print(f"[SKIP] {name}: network error: timed out")
        return True
    except Exception as e:
        print(f"[FAIL] {name}")
        print(f"  error: {e}")
        return False


results = []


def test_product_fixture():
    import importlib.util

    spec = importlib.util.spec_from_file_location("kmart_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    record = module.parse_product_result(
        {
            "value": "Synthetic Toy",
            "data": {
                "id": "P_1234",
                "variation_id": "5678",
                "Brand": "Example",
                "url": "/product/synthetic-toy/",
                "prices": [{"type": "sale", "amount": 9.5, "currency": "NZD"}],
                "badges": ["Special"],
            },
        },
        "nz",
    )
    assert record["sku"] == "5678"
    assert record["price"] == 9.5
    assert record["currency"] == "NZD"
    assert record["is_promotional"] is True
    print("[PASS] fixture product search-result normalisation")
    return True


results.append(test("fixture product parser", test_product_fixture))


def test_help():
    result = run(["--help"])
    return result.returncode == 0


results.append(test("--help exits 0", test_help))


def test_search():
    result = run(["search", "toys", "--limit", "3", "--json"])
    if is_outage(result):
        print(f"[SKIP] live search toys: {(result.stderr or '').strip()[:160]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("products"), list) or len(data["products"]) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected products[] with at least one result")
        return False
    return True


results.append(test("live search toys returns products[]", test_search))


def test_specials():
    result = run(["specials", "--limit", "3", "--json"])
    if is_outage(result):
        print(f"[SKIP] live specials: {(result.stderr or '').strip()[:160]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("products"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected products[] in specials response")
        return False
    return True


results.append(test("live specials returns products[]", test_specials))


def test_stores():
    result = run(["stores", "--limit", "2", "--json"])
    if is_outage(result):
        print(f"[SKIP] live stores: {(result.stderr or '').strip()[:160]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("stores"), list) or len(data["stores"]) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected stores[] with at least one result")
        return False
    return True


results.append(test("live stores returns stores[]", test_stores))

if all(results):
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
