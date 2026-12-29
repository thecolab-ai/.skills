#!/usr/bin/env python3
"""Offline offer integrity checks."""
from contextlib import redirect_stdout
import io
import re
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def reply(page, final=cli.URL):
    return page.encode(), "text/html", final


def cases():
    page = check_fixture()
    blank = re.sub("<section>.*?</section>", "<section></section>", page, flags=re.S)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(blank)):
        data = cli.request([])
        assert data["results"] == [] and data["meta"]["partial"]
        assert "No current offers listed" in data["meta"]["note"]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["coffee", "--json"]) == 0
        assert json.loads(out.getvalue())["results"] == []
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["coffee"]) == 0
        assert "No current offers listed" in out.getvalue() and cli.URL in out.getvalue()
    card = page.split("<section>")[1].split("</section>")[0]
    other = card.replace("779", "780").replace("tea &amp; coffee", "juice")
    for broken in (other.replace("02.01", "30.02"), other.replace("data-offer-tile-termsandconditions", "other"),
                   other.replace('id="780"', 'id="781"'), other.replace("blends", "\ufffd"),
                   other.replace("blends", "&#xfffd;")):
        mixed = page.replace("</section>", broken + "</section>")
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(mixed)):
            data = cli.request([])
            meta = data["meta"]
            assert meta["total"] == 2 and meta["returned"] == 1 and meta["partial"]
            assert meta["skipped_count"] == 1 and meta["skipped"] == ["Example juice"]
            assert "Example juice" in meta["note"] and data["results"][0]["item"] == "Example tea & coffee"
            assert cli.request(["juice"])["error"]["code"] == 6
    duplicate = page.replace("</section>", other.replace("780", "779") + "</section>")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(duplicate)):
        assert cli.request([]).get("error", {}).get("code") == 6
    for bad in (page.replace("</html>", '<a href="/offers/page/2/">Next</a></html>'),
                page.replace("</html>", '<a href="?page=2">2</a></html>'),
                blank.replace("</section>", "Unavailable</section>"), page.replace("se-tiles__tile", "other"),
                blank.replace("<section>", "<a rel='next'></a><section>")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(bad)):
            assert cli.request([])["error"]["code"] == 6
    assert not cli.parse(page, date(2020, 1, 2))[0]["past_end_date_in_sydney"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page)) as fetch:
        assert cli.request([" "])["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.return_value = reply(page, cli.URL + "?page=2")
        assert cli.request([])["error"]["code"] == 6
        fetch.return_value = reply(page, cli.URL + "/")
        assert cli.request([])["results"]
        assert cli.request(["unknown"])["error"]["code"] == 2
        assert cli.request(["MY 7"])["meta"]["returned"] == 1
        assert cli.request(["blends"])["error"]["code"] == 2
        data = cli.request(["--conditions", "blēnds"])
        assert data["meta"]["returned"] == 1 and "exclusions" in data["meta"]["note"]
        assert data["results"][0]["conditions"][0] == "Excludes example blends."
        for old, new in (("02.01", "30.02"), ("Valid to", "Until"),
                         ('id="779"', 'id="700"'), ("</aside>", ""),
                         ("</section>", "Show more</section>"), ("$9", "9"),
                         ("</html>", ""), ("New in-store", "Next"),
                         ("</p>", "</p>Excluded"), ("</section>", '<a rel = next>')):
            fetch.return_value = reply(page.replace(old, new))
            result = cli.request([])
            assert result["error"]["code"] == 6 and not result["results"], old
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.request([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request([])["error"]["code"] == 5



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("cards_terms_dates_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
