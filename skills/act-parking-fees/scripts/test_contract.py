#!/usr/bin/env python3
"""Audit the skill and exercise ACT parking tables without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("parking_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_redirects():
    from unittest import TestCase
    from unittest.mock import patch
    import cli

    url = cli.URL
    canonical = url + "/"
    invalid = (url + "/other", url + "?page=2")
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", canonical)
        assert cli.fetch_text(url) == "page"
        for final in invalid:
            fetch.return_value = (b"page", "text/html", final)
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    import cli
    from unittest.mock import patch
    from argparse import Namespace
    with patch.object(cli, "fetch_text", return_value="page"), patch.object(
            cli, "parse", return_value=("2020-07-01", [{"group": "short"}], [], "", "")):
        result = cli.lookup(Namespace(group="all"))
        assert "Old schedule" in result["meta"]["warning"]

    raise SystemExit(main())
