#!/usr/bin/env python3
"""Offline Smeg Australia manuals and appliance specifications checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        assert run(ITEM.lower())[0] == 0
        for key in ("</html>", "EXAMPLE", "code", "detail__label", "detail__txt", "product-detail__trigger", "qr/"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        for link in ("<link href='?page=2' rel=next>", '<a href="?page=2"><span>Next</span></a>'):
            fetch.return_value = PAGE.replace("</html>", link + "</html>")
            assert run(ITEM)[0] == 6, link
        fetch.return_value = PAGE.replace("598 mm", "")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.split("<a href=")[0] + "</html>"
        assert run(ITEM)[1]["meta"]["documents"] is None
        fetch.return_value = PAGE.replace('<span class="code">', '<span id="h1-title3-1" class="code">')
        assert run(ITEM)[0] == 0, "Smeg heading ID variant"
        fetch.return_value = fetch.return_value.replace(">EXAMPLE</span>", ">OTHER</span>")
        assert run(ITEM)[0] == 6
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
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
        result["checks"].extend(["model documents and specifications", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
