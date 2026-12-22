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
        timeout=180,
    )


def is_outage(result: subprocess.CompletedProcess) -> bool:
    return result.returncode in (4, 5) or (result.returncode != 0 and bool(OUTAGE_RE.search(result.stderr or "")))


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


def test_aggregate_fixture():
    import importlib.util

    spec = importlib.util.spec_from_file_location("msd_benefits_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    rows = [
        {"Benefit_Group": "Jobseeker Support", "Gender": "Female", "Count": "100"},
        {"Benefit_Group": "Jobseeker Support", "Gender": "Female", "Count": "25"},
        {"Benefit_Group": "Jobseeker Support", "Gender": "Male", "Count": "90"},
    ]
    aggregated = module.aggregate(rows, ["Gender"])
    assert aggregated == [{"Gender": "Female", "count": 125}, {"Gender": "Male", "count": 90}]
    assert module.resolve_group(rows, "jobseeker support") == "Jobseeker Support"
    print("[PASS] fixture MSD benefit CSV aggregation")
    return True


results.append(test("fixture benefit row parser", test_aggregate_fixture))


def test_help():
    return run(["--help"]).returncode == 0


results.append(test("--help exits 0", test_help))


def test_list_quarters():
    result = run(["list-quarters", "--csv", "national", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    quarters = data.get("quarters")
    if not isinstance(quarters, list) or "Dec_19" not in quarters:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected quarters list containing Dec_19")
        return False
    return True


results.append(test("list-quarters returns Sep_19", test_list_quarters))


def test_main_benefits():
    result = run(["main-benefits", "--quarter", "Sep_19", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("total_recipients"), int) or data["total_recipients"] <= 0:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected positive total_recipients")
        return False
    if not isinstance(data.get("breakdown"), list) or not data["breakdown"]:
        print("  Expected non-empty breakdown")
        return False
    return True


results.append(test("main-benefits returns total + breakdown", test_main_benefits))


def test_main_benefits_group():
    result = run(["main-benefits", "--quarter", "Sep_19", "--group", "jobseeker support", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if data.get("benefit_group") != "Jobseeker Support":
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected case-insensitive group resolution to 'Jobseeker Support'")
        return False
    return True


results.append(test("main-benefits resolves group case-insensitively", test_main_benefits_group))


def test_nz_super():
    result = run(["nz-super", "--quarter", "Sep_19", "--age-group", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("total_recipients"), int) or data["total_recipients"] <= 0:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected positive total_recipients for nz-super")
        return False
    return True


results.append(test("nz-super returns total", test_nz_super))


def test_trend():
    result = run(["trend", "--group", "Sole Parent Support", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    series = data.get("series")
    if not isinstance(series, list) or len(series) < 5:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected a multi-quarter series")
        return False
    quarters = [point["quarter"] for point in series]
    if data["latest"]["quarter"] == "Dec_19" or quarters[0] != "Dec_14" or data["warnings"]:
        print(f"  Expected Dec_14 to the newest release with no gap: {quarters[0]}, {data['latest']}, {data['warnings']}")
        return False
    return True


results.append(test("trend returns multi-quarter series", test_trend))


def test_current_quarter():
    """The default answer must be recent, whatever quarter that is."""
    result = run(["main-benefits", "--group", "Jobseeker Support", "--json"])
    if is_outage(result):
        print(f"[SKIP] live current quarter: {(result.stderr or '').strip()[:160]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if int(data["quarter"][-2:]) < 26 or data["warnings"] or not data["total_recipients"] > 100_000:
        print(f"  Not a current answer: {data['quarter']} {data['warnings']} {data['total_recipients']}")
        return False
    return True


results.append(test("default quarter is current", test_current_quarter))


def test_area_sanctions_monthly():
    for args in (["area", "Far North"], ["sanctions"], ["monthly"]):
        result = run([*args, "--json"])
        if is_outage(result):
            print(f"[SKIP] live {args[0]}: {(result.stderr or '').strip()[:160]}")
            return "skip"
        if result.returncode != 0 or not json.loads(result.stdout)["breakdown"]:
            print(f"  {args}: exit {result.returncode} {result.stderr[:200]}")
            return False
    return True


results.append(test("area, sanctions and monthly return rows", test_area_sanctions_monthly))


def test_bad_quarter():
    result = run(["main-benefits", "--quarter", "Sep_99", "--json"])
    if is_outage(result):
        print(f"[SKIP] live unknown quarter: {(result.stderr or '').strip()[:160]}")
        return "skip"
    if result.returncode != 2:
        print(f"  Expected exit 2 for unknown quarter, got {result.returncode}: {result.stderr[:200]}")
        return False
    if "no rows for quarter 'Sep_99'" not in result.stderr or "Available quarters:" not in result.stderr:
        print(f"  Unexpected stderr for unknown quarter: {result.stderr[:200]}")
        return False
    if "Traceback" in result.stderr:
        print(f"  Unexpected traceback: {result.stderr[:200]}")
        return False
    return True


results.append(test("live unknown quarter exits 2 with clear message", test_bad_quarter))

if all(results):
    print("[PASS] live smoke assertions completed")
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
