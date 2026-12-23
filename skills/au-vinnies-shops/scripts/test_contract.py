#!/usr/bin/env python3
"""Check regional matching, partial data and errors offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import re
from unittest.mock import patch

import cli
from smoke_test import INDEX, LIST, SHOP, ROOT, fixture
from contract_test import audit_skill


def check(args, replies, code=0):
    with patch.object(cli, "fetch", side_effect=replies), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.ROOT)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


class Python310DateTime(datetime):
    """Apply Python 3.10 fractional second rules on newer interpreters too."""
    @classmethod
    def fromisoformat(cls, value):
        fraction = re.search(r"T[0-9:]+\.([0-9]+)", value)
        if fraction and len(fraction[1]) not in (3, 6):
            raise ValueError("Invalid fractional seconds on Python 3.10")
        return super().fromisoformat(value)


def scenarios():
    fixture()
    find = ["qld", "--find", "4178"]
    shop = ["QLD", "--shop", "vinnies-wynnum"]
    with patch.object(cli, "datetime", Python310DateTime):
        for fraction, padded in [("", "000000"), (".5", "500000"), (".56", "560000"), (".123", "123000")]:
            xml = INDEX.replace(".13Z", fraction + "Z")
            stamp = check(find, [LIST, xml])["meta"]["latest_data"]
            assert stamp == f"2026-12-07T05:20:48.{padded}+00:00"
    meta = check(find, [LIST, INDEX])["meta"]
    assert meta["paging_complete"] and meta["returned"] == 1
    assert meta["latest_data"].startswith("2026-12-07")
    check(["QLD", "--find", "edith street"], [LIST, INDEX])
    check(["NT", "--find", "test"], [], 2)
    check(["QLD", "--find", "178"], [], 2)
    check(["QLD", "--find", "0000"], [LIST, INDEX], 2)
    check(["QLD", "--shop", "unknown"], [LIST, INDEX], 2)
    check(find + ["--page", "2"], [], 2)
    result = check(shop, [LIST, INDEX, SHOP.replace("Closed", "")])
    assert result["results"][0]["public_holidays"] is None
    changed = SHOP.replace("8:00 AM - 4:00 PM", "Closed").replace("Closed</p></html>", "ALL PUBLIC HOLIDAYS</p></html>")
    row, = check(shop, [LIST, INDEX, changed])["results"]
    assert row["displayed_hours"]["Friday"] == "Closed" and row["public_holidays"] == "ALL PUBLIC HOLIDAYS"
    for xml in ["", INDEX[:-25], INDEX.replace("2026", "2099"), INDEX.replace("wynnum", "new")]:
        check(find, [LIST, xml], 6)
    for page in [LIST.replace("break-words", "changed"), LIST.replace("<ul>", '<a rel="next">'), ""]:
        check(find, [page, INDEX], 6)
    for field in ("</html>", "Public Holidays:", "Sunday", "wynnum", "Monday"):
        check(shop, [LIST, INDEX, SHOP.replace(field, "")], 6)
    check(find, [cli.nzfetch.Blocked("403")], 4)
    check(shop, [LIST, INDEX, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert check(find, [LIST, limited], 4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        scenarios()
        report["checks"].append("regional directory, links, visible hours, failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
