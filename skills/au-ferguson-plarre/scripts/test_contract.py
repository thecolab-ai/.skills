#!/usr/bin/env python3
"""Offline Ferguson Plarre price and coverage regressions."""
from contextlib import redirect_stdout
import io
import json

from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    for rel in ("nofollow next", "prev"):
        paged = PAGE.replace("</html>", f'<a rel="{rel}" href="?page=2">More</a></html>')
        assert sample(page=paged)["error"]["code"] == 6
    blank = cli.CARD.sub("", PAGE).replace("1 - 4 of 4", "0 - 0 of 0")
    assert sample(page=blank.replace("<body>", "<body>Service unavailable"))["error"]["code"] == 6
    empty = sample(page=blank)
    assert empty["results"] == [] and "No products listed" in empty["meta"]["note"]
    assert sample(page=blank.replace("0 - 0", "1 - 0"))["error"]["code"] == 6
    assert sample(page=blank.replace("</section>", "Maintenance</section>"))["error"]["code"] == 6
    assert sample(page=blank.replace("</section>", "Products unavailable</section>"))["error"]["code"] == 6
    for args in ([], ["unknown"], ["lunch", "--page", "2"]):
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([*args, "--json"]) == 2
        assert json.loads(out.getvalue())["error"]["type"] == "invalid_input"
    for term in (" ", "missing"):
        assert sample("--find", term)["error"]["code"] == 2
    for old, new in (("4 of 4", "4 of 40"), ("4 of 4", "3 of 3"), ("</html>", ""),
                     ("<section class", "<section hidden class"), ("<body>", '<body><a rel="next">'),
                     ("cakes-to-share", "cupcakes"), ("</article>", ""), ("1 - 4", "2 - 4")):
        assert sample(page=PAGE.replace(old, new))["error"]["code"] == 6
    for old, new in (("$16.00", ""), ("$19.00", "n/a"), ("min. 3", "per dozen"),
                     ("$16.00", "$16.00 $23.00"), ("u-tc--brand-red", "new-price"),
                     ("<article class", "<article hidden class"), ('href="/berry-pack"', 'href="//other.invalid"')):
        page = PAGE.replace(old, new, 1)
        data = sample(page=page)
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 3, data
        assert "Berry & Cream" in m["skipped"][0]
        assert sample("--find", "Berry", page=page)["error"]["code"] == 6
    assert sample(page=PAGE.replace("/round", "/photo"))["meta"]["skipped_count"] == 2
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4)):
        failure = sample(page=exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "45"


def check_redirects():
    url = cli.BASE + "/cakes-to-share"
    page = PAGE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        canonical = url.replace(cli.HOST, cli.HOST + ":443").rstrip("/") + "/#top"
        fetch.return_value = (page.encode(), "text/html", canonical)
        assert cli.fetch(url) == page
        fetch.return_value = (page.encode(), "text/html", url.rstrip("/") + "/archive")
        assert cli.lookup(["cakes"])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    tests()
    raise SystemExit(run_contract_test(ROOT))
