#!/usr/bin/env python3
"""Check certificate tables offline and the full Registry schedule live."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    excerpt = (Path(__file__).resolve().parents[1] / "tests/fixtures/birth.html").read_text()
    intro = ('<meta property="article:modified_time" content="2026-12-10" />'
             '<h2>Information</h2>Processing times are for complete applications. '
             'Our processing times do not include delivery. Priority services are only for some types. '
             'Fees listed on this page are current as of 1 July 2026. Some certificates will incur fees. '
             'If your application requires international postage fees apply. ')
    page = intro + excerpt + "<h2>Contact us</h2></html>"
    now = date(2026, 12, 23)
    with patch.object(cli, "TOPICS", {k: cli.TOPICS[k] for k in ("newborn", "birth")}):
        (newborn, birth), meta = cli.parse(page, now)
        assert meta["fees_as_of"] == "2026-07-01"
        assert newborn["blocks"][0]["rows"][0] == ["Registration of birth", "Free"]
        rows = birth["blocks"][0]["rows"]
        assert rows[0][1:] == ["Standard service $70", "Priority service $105"]
        assert rows[1] == ["Online application", "Up to 3 weeks", "Up to 2 weeks"]
        assert rows[-1][-1] is None and birth["warning"]
        assert birth["blocks"][-2]["rows"][1][-1] == "Not available"
        for bad in ("", page[:-10], page.replace("Standard service $70", "Standard service"),
                    page.replace("Priority service", "Express"), page.replace("Postal application", ""),
                    page.replace("<td>", "<td colspan='2'>", 1), page.replace("2026-12-10", "2099-01-01"),
                    page.replace("1 July 2026", "1 July 2025"), page.replace("</table>", "", 1)):
            try:
                cli.parse(bad, now)
            except ValueError:
                continue
            raise AssertionError("Damaged or expired schedule accepted")
    assert cli.lookup(["unknown"])["error"]["code"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            failure = cli.lookup(["birth"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: service columns, conditions, dates, missing data and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    assert data["meta"]["paging_complete"] and len(data["results"]) == len(cli.TOPICS)
    print("[PASS] live Registry schedule", data["meta"]["fees_as_of"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
