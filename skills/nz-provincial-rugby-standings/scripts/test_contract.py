#!/usr/bin/env python3
"""Offline command, format and transport checks."""
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(audit))
    assert audit["ok"]
    page = fixture()
    check = subprocess.run([sys.executable, cli.__file__, "--bad", "--json"],
                           capture_output=True, timeout=5)
    assert check.returncode == 2 and json.loads(check.stdout)["error"]["code"] == 2

    def request(html, *args):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(html.encode(), "", cli.URL)):
            return cli.run(["standings", *args, "--json"])

    assert request(page, "--team", "northland")["results"][0]["difference"] == 136
    assert request(page, "--team", " ")["error"]["code"] == 2
    assert request(page, "--team", "unknown")["error"]["code"] == 6  # partial
    balanced = page.replace(">7</td>", ">2</td>").replace(">3</td>", ">8</td>")
    balanced = balanced.replace(">344<", ">169<").replace(">208<", ">240<").replace(">+136<", ">-71<")
    assert not request(balanced)["meta"]["partial"]
    assert request(balanced, "--team", "unknown")["error"]["code"] == 2
    bad = request(page.replace(">+71<", ">?<"))
    assert bad["meta"]["skipped"] == ["row 1 (Canterbury)"]
    assert bad["results"][0]["team"] == "Northland"
    for broken in ("", page[:-10], page.replace(">PF<", ">F<"),
                   page.replace("18 Oct 2026", "18 Oct 2024"),
                   page.replace("</section>", '<a rel="next">2</a></section>'),
                   page.replace("<tbody>", "<tbody><tr>")):
        assert request(broken)["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.run(["standings"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    main()
