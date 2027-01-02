#!/usr/bin/env python3
"""Fixture checks, then one live read of the calendar and one of the document library."""
import cli
from test_contract import library, listing, one_event


def live(label: str, argv: list[str], good) -> bool:
    data = cli.run([*argv, "--json"])
    if "error" in data:
        skipped = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", label, data["error"]["message"])
        return skipped
    passed = good(data)
    print("[PASS]" if passed else "[FAIL]", label, len(data["results"]), "results, latest", data["meta"].get("latest_data"))
    return passed


def main() -> int:
    listing()
    one_event()
    library()
    print("[PASS] fixture calendar, event page and document library")
    past = live("live past meetings", ["meetings", "--past", "--limit", "3"],
                lambda d: len(d["results"]) == 3 and d["meta"]["calendar_entries_read"] >= 3)
    papers = live("live order papers", ["documents", "--type", "order-paper", "--limit", "3"],
                  lambda d: len(d["results"]) == 3 and d["meta"]["documents_in_search"] > 300)
    return 0 if past and papers else 1


if __name__ == "__main__":
    raise SystemExit(main())
