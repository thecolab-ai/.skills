#!/usr/bin/env python3
"""Verify the Board's public display without printing practitioner identities."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] exact number, displayed status and scoped conditions")
    try:
        doc = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={cli.HOST}, timeout=15, max_bytes=2_000_000)
        rows, skipped = cli.entries(doc)
        if not rows or skipped:
            raise ValueError("Unverified entries")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
        return 0
    except ValueError:
        print("[FAIL] Cannot verify the live register")
        return 1
    print("[PASS] live display fields verified for", len(rows), "entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
