#!/usr/bin/env python3
"""Offline store list, duplicate, filter and failure checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

from smoke_test import cli, fixtures, PAGE, ONE_STATE
from contract_test import run_contract_test


def check(args, code, page=PAGE):
    with patch.object(cli, "STATES", ONE_STATE), patch.object(cli.nzfetch, "fetch_text") as fetch:
        if isinstance(page, Exception):
            fetch.side_effect = page
        else:
            fetch.return_value = page
        out = StringIO()
        with redirect_stdout(out):
            assert cli.main([*args, "--json"]) == code
        data = json.loads(out.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
        return data


def main():
    fixtures()
    assert check(["--state", "nsw", "--place", "2015"], 0)["meta"]["returned"] == 1
    assert check(["--place", "wyndham"], 0)["results"][0]["name"] == "Alexandria"
    for args in (["--state", "xxx"], ["--place", ""], ["--place", "missing"], ["--place", "215"]):
        check(args, 2)
    for page in ("", PAGE[:-10], PAGE.replace("Alexandria", "New", 1),
                 PAGE.replace("store-info--hours", "other"), PAGE.replace("Fri:", "Mon:"),
                 PAGE.replace("Fri: 9:00am - 6:00pm<br>", ""), PAGE.replace("View Store Page", "Gone"),
                 PAGE.replace(cli.HOLIDAYS, "<h4>Vet</h4>A<h4>Vet</h4>B" + cli.HOLIDAYS),
                 PAGE.replace("</html>", '<a rel="next"></a></html>')):
        check([], 6, page)
    check([], 4, cli.nzfetch.Blocked("403"))
    check([], 5, cli.nzfetch.FetchError("timeout"))
    err = check([], 4, cli.nzfetch.RateLimited("429", retry_after="120"))
    assert err["error"]["retry_after"] == "120"
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
