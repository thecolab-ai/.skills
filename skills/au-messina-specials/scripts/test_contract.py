#!/usr/bin/env python3
"""Offline rotation, card, date and network checks."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import json
from unittest.mock import patch

from smoke_test import PAGE, ROOT, TODAY, cli, fixtures
from contract_test import audit_skill


def invoke(reply, expected, *args):
    with patch.object(cli, "datetime") as clock, patch.object(cli, "fetch", side_effect=[reply]), \
            redirect_stdout(StringIO()) as out:
        clock.now.return_value.date.return_value = TODAY
        assert cli.main([*args, "--json"]) == expected
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def checks():
    fixtures()
    assert invoke(PAGE, 0)["meta"]["paging_complete"]
    invoke(PAGE, 2, "--store", "Sydney")
    assert "ended" in cli.parse(PAGE, date(2027, 1, 6))["meta"]["note"]
    for day in (date(2026, 11, 30),):
        try:
            cli.parse(PAGE, day)
        except ValueError as exc:
            assert "Outside" in str(exc)
        else:
            raise AssertionError("Out-of-range rotation accepted")
    for old, new in (("</html>", ""), ("2027-01-05", "2026-01-05"), ("1 December", "2 December"),
                     ("startISO", "changed"), ("$RC", "absent"), ("<article>", ""),
                     ("</section>", '<a rel="next">Next</a></section>'),
                     ("</section>", '<a href="?page=2" rel = "next">More</a></section>'),
                     ("/specials/pandoro", "/specials/sample-co"), ('aria-label="View', 'aria-label="Other')):
        invoke(PAGE.replace(old, new), 6)
    for old, new, position in (("Italian Brioche Gelato", "", 1), ("View PANDORO", "View OTHER", 1),
                               ("/specials/pandoro", "https://example.org", 1),
                               ("Milk Gelato", "&#xfffd;", 2), ("<p>Counter only.</p>", "", 2),
                               ("<span>PANDORO", "<span hidden>PANDORO", 1),
                               ("<span>PANDORO", '<span style="visibility:hidden">PANDORO', 1),
                               ("<p>Counter only.", '<p style="text-decoration:line-through">Counter only.', 2)):
        meta = invoke(PAGE.replace(old, new), 0)["meta"]
        assert meta["partial"] and meta["skipped_count"] == meta["returned"] == 1
        assert meta["skipped"][0]["position"] == position and meta["total"] == 2
    invoke("", 6)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    invoke(cli.nzfetch.Blocked("403"), 4)
    assert invoke(cli.nzfetch.RateLimited("429", retry_after="45"), 4)["error"]["retry_after"] == "45"


def check_redirects():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", cli.URL + "/")):
        assert cli.fetch(cli.URL) == PAGE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", cli.URL + "/archive")):
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    import re
    page = re.sub(r"<article.*?</article>", "", PAGE, flags=re.S)
    invoke(page, 6)  # Server still lists specials.
    page = page.replace(r',"{\"special\":{}}"', "")
    invoke(page.replace("</section>", "Error</section>"), 6)
    invoke(page, 6)
    import cli
    assert not cli.age_warning(0)
    assert "This rotation has ended" in cli.age_warning(1)
    report = audit_skill(ROOT)
    if report["ok"]:
        checks()
        report["checks"].extend(["rotation dates", "partial cards", "network failures"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
