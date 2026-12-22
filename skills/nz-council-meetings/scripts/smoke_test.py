#!/usr/bin/env python3
"""Small live smoke test: one table-layout council, one card-layout council, one search."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
FIXTURES = CLI.parents[1] / "tests" / "fixtures"
sys.path.insert(0, str(CLI.parent))

import infocouncil  # noqa: E402


def run(*args: str) -> tuple[int, dict]:
    done = subprocess.run([sys.executable, str(CLI), *args, "--json"], capture_output=True, text=True, timeout=120, check=False)
    return done.returncode, json.loads(done.stdout)


def check_table(payload: dict) -> None:
    meetings = payload["results"]
    assert meetings and all(m["date"].startswith("2025-0") and m["start"][-6:] in ("+13:00", "+12:00") for m in meetings)
    assert any(d["type"] == "minutes" for m in meetings for d in m["documents"])


def check_cards(payload: dict) -> None:
    assert payload["results"][0]["layout"] == "cards" and payload["results"][0]["newest_meeting"]


def check_search(payload: dict) -> None:
    assert payload["results"] and payload["meta"]["search"]["agendas_searched"] >= 1
    assert all("wmmp" in item["item_title"].lower() for item in payload["results"])


def check_fixtures() -> None:
    for name, layout in (("table-listing", "table"), ("table-slash-dates", "table"), ("cards-listing", "cards")):
        page = (FIXTURES / f"{name}.html").read_text(encoding="utf-8")
        listing = infocouncil.parse_listing(page, "https://hastings.infocouncil.biz/")
        assert listing["layout"] == layout and listing["meetings"]


CASES = (
    ("an earlier year at a table-layout council", check_table,
     ("meetings", "--council", "taupo", "--from", "2025-02-01", "--to", "2025-03-31")),
    ("coverage of the card-layout council", check_cards, ("coverage", "--council", "christchurch")),
    ("agenda item search", check_search,
     ("search", "wmmp", "--council", "hastings", "--committee", "joint waste futures", "--from", "2026-12-01", "--to", "2026-12-10")),
)


def main() -> int:
    passed = failed = skipped = 0
    try:
        check_fixtures()
        print("[PASS] fixture listing layouts")
    except (AssertionError, ValueError) as exc:
        failed += 1
        print(f"[FAIL] fixture listing layouts: {exc}")
    for name, check, args in CASES:
        try:
            code, payload = run(*args)
            if code in (4, 5):
                skipped += 1
                print(f"[SKIP] live {name}: {payload['error']['message']}")
                continue
            assert code == 0, payload.get("error")
            check(payload)
        except (AssertionError, KeyError, IndexError, TypeError, ValueError, subprocess.TimeoutExpired) as exc:
            failed += 1
            print(f"[FAIL] live {name}: {exc}")
        else:
            passed += 1
            print(f"[PASS] live {name}")
    print(f"{passed} live passed, {failed} failed, {skipped} skipped")
    if not passed and not failed:
        print("gated: the sites could not be reached, so nothing live was verified")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
