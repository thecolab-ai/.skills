#!/usr/bin/env python3
"""Read one small region and its first listed cellar door profile."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture region, paging, facility labels and profile")
    try:
        rows, pages = cli.directory(cli.DIRECTORY + "?filter-region=waitaki-valley", "waitaki-valley")
        doors = [r for r in rows if "Cellar Door" in r["listed_facilities"]]
        assert pages and doors
        print(f"[PASS] live directory, {len(rows)} Waitaki Valley matches")
        row = cli.profile(doors[0]["profile_url"])
        assert row["name"] == doors[0]["name"]
        print("[PASS] live winery profile name matches card")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] NZ Wine directory: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
