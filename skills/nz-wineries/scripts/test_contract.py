#!/usr/bin/env python3
"""Exercise region confirmation, facility labels, pagination and profiles."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"


def check_fixtures():
    listing = ["list", "waitaki-valley"]
    detail = ["profile", "river-t-estate-wines"]
    page = (FIXTURES / "directory.html").read_text()
    profile = (FIXTURES / "profile.html").read_text()

    def run(args, code=0, pages=None):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=pages or [page]), redirect_stdout(out):
            actual = cli.main([*args, "--json"])
        result = json.loads(out.getvalue())
        assert actual == code, result
        meta = result["meta"]
        assert meta["source_url"].startswith(cli.ROOT) and meta["publisher"]
        assert meta["retrieved_at"].endswith("Z") and "latest_data" not in meta
        if code:
            assert not result["results"] and result["error"]["code"] == code
            return result["error"]
        assert meta["paging_complete"] and meta["total"] == len(result["results"])
        assert meta["update_date"] is None and "elsewhere" in meta["warning"]
        return result["results"]

    assert run(listing)[0]["listed_facilities"] == []
    assert run(listing + ["--facility", "restaurant"])[0]["slug"] == detail[1]
    assert len(run(listing + ["--name", "RIVER"])) == 1
    assert run(detail, pages=[profile])[0]["cellar_door_address"].endswith("RD 6K, Oamaru, 9494")
    missing = profile.partition("<h4")[0] + "</html>"
    assert run(detail, pages=[missing])[0]["cellar_door_address"] is None
    run(detail, 6, [profile.replace("item-text", "other")])
    run(["profile", "../bad"], 2)
    run(["list", "unknown"], 2)
    run(listing + ["--facility", "cafe"], 2)
    run(listing + ["--name", "absent"], 2)
    for bad in ("", page[:-10], page.replace(" checked", ""), page.replace("Restaurant", "Bar"),
                page.replace("item-title", "unknown"), page.replace("waitaki-valley", "nelson")):
        run(listing, 6, [bad])
    next_link = f'<a href="{cli.DIRECTORY}?filter-region=waitaki-valley&amp;page=2#active-top" class="u-ml">Next</a>'
    first = page.replace("</html>", "Displaying 1 to 2 of 4" + next_link + "</html>")
    second = page.replace('waitaki-valley">', 'waitaki-valley&amp;page=2">', 1)
    second = second.replace("</html>", "Displaying 3 to 4 of 4</html>")
    with patch.object(cli, "PAGE_SIZE", 2):
        final = second.replace("/en/winery/", "/en/winery/sample-")
        assert len(run(listing, pages=[first, final])) == 4
        run(listing, 6, [first, second])
        run(listing, 6, [first, first])
        run(listing, 6, [first.replace(next_link, "")])
        run(listing, 6, [first, final.replace("of 4", "of 6")])
        run(listing, 5, [first, cli.nzfetch.FetchError("timeout")])
    run(listing, 4, [cli.nzfetch.Blocked("challenge")])
    err = run(listing, 4, [cli.nzfetch.RateLimited("HTTP 429", retry_after="30")])
    assert err["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("directory_and_profile")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
