#!/usr/bin/env python3
"""Offline Westinghouse product checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import MAP, ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=MAP) as fetch:
        for args in ([""], ["../abc"], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        for args in (["WBE5300SC-L"], ["WSF"], ["ZZZ", "--list"]):
            assert run(*args)[0] == 2
        for bad in ("", MAP[:-20], MAP.replace("2026-", "2999-"), MAP.replace("dishwashing", "washing"),
                    MAP.replace("+00:00", ""), MAP.replace("lastmod", "date")):
            fetch.return_value = bad
            assert run(ITEM)[0] == 6
        for key in ("</html>", "845 mm", "Total width", "598", 'data-countries=""', "WSF6602WC",
                    "class=\"dimension\"", "H(mm)", "20 </span>"):
            fetch.side_effect = [MAP, PAGE.replace(key, "" if key.startswith("20") else "changed", 1)]
            assert run(ITEM)[0] == 6, key
        alternate = PAGE.replace("Total ", "Total product ")
        fetch.side_effect = [MAP, alternate]
        code, doc = run(ITEM)
        assert not code and doc["results"][1] == dict(label="Total product width (mm)", value="598 mm")
        fetch.side_effect = [MAP, alternate.replace("598 mm", "599 mm", 1)]
        assert run(ITEM)[0] == 6
        width = next(line for line in alternate.splitlines() if "Total product width" in line)
        fetch.side_effect = [MAP, PAGE.replace("</ul>", width.replace("598 mm", "599 mm") + "</ul>")]
        assert run(ITEM)[0] == 6
        fetch.side_effect = [MAP, cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["sitemap dates", "dimensions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
