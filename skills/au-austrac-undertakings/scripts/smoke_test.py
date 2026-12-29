#!/usr/bin/env python3
"""Check both AUSTRAC sections and request the live register once."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/register.html"
    page = sample.read_text(encoding="utf-8")

    def query(*args, body=page):
        with patch.object(cli, "fetch_text", return_value=body):
            return cli.run([*args, "--json"], date(2026, 12, 23))

    full = query()
    assert full["meta"]["latest_data"] == "2026-12-04" and full["meta"]["retrieved_at"].endswith("Z")
    assert full["meta"]["total"] == 6 and not full["meta"]["partial"]
    assert full["results"][0]["pdf_url"].startswith("https://www.austrac.gov.au/sites/default/files/")
    varied, original = query("--name", "custom   house")["results"]
    assert varied["organisation"].startswith("(Varied)") and varied["year_commenced"] == 2016
    assert original["year_commenced"] == 2014 and original["section"] == "Concluded"
    assert query("--section", "ONGOING")["meta"]["total"] == 2
    assert query("--name", "PayPal", "--section", "ongoing")["error"]["code"] == 2
    assert query("--section", "current")["error"]["code"] == 2
    assert query("--name", " ")["error"]["code"] == 2
    for rel in ("next", '"external next"', "'next alternate'", '"NEXT"'):
        link = f'<a rel={rel} href="/more">Next page</a>'
        assert query(body=page.replace("</html>", link + "</html>"))["error"]["code"] == 6
    for bad in ("", page[:-10], page.replace('body-copy"', 'body-copy" hidden'), page.replace("Year commenced", "Year ended"), page + '<a rel="next">',
                page.replace("4 Dec 2026", "4 Dec 2027"),
                page.replace("<tbody>", "<tbody hidden>"), page.replace("</tr>", "", 1)):
        assert query(body=bad)["error"]["code"] == 6
    for old, new in (("bet365</a>", "\ufffd</a>"), ("Hillside", "<del>Hillside</del>"),
                     ("www.austrac.gov.au/sites/", "invalid.example/sites/"), ("<td>2026", "<td>2030")):
        bad = page.replace(old, new, 1)
        result = query(body=bad)
        assert result["meta"]["partial"] and result["meta"]["total"] == 5
        assert result["meta"]["skipped"][0]["section"] == "Ongoing"
        assert query("--name", "Hillside", body=bad)["error"]["code"] == 6
    with patch.object(cli, "fetch_text") as fetch:
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        error = cli.run([])["error"]
        assert error["code"] == 4 and error["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("blocked")
        assert cli.run([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


def main():
    fixtures()
    print("[PASS] fixture sections, years, partial rows and failures")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert data["results"] and m["total"] + m["skipped_count"] == m["source_entries"]
    assert all(r["section"] in cli.LISTS and r["year_commenced"] for r in data["results"])
    print("[PASS] live", m["total"], "undertakings,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
