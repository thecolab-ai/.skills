#!/usr/bin/env python3
"""Offline checks of nz-mcert-releases against the first two pages of the catalogue (its total set to 20) and three documents."""
import json
import re
from datetime import datetime

import cli
import common
from contract_test import audit_skill
from harness import SKILL, ask, bad, check_outages, fixture, good

SECOND = cli.HOME + "?start=10"
BYLAWS, TRANSPORT = cli.HOME + "bylaw-system/", cli.HOME + "transport-network-performance-report/"
OIA = cli.HOME + "oia-response-to-mcert2026-011077-ai-use-in-official-information-act-oia-responses/"


def check_fixtures() -> None:
    one, two = fixture("page-1.html"), fixture("page-2.html")
    pages = {cli.HOME: one, SECOND: two, BYLAWS: fixture("bylaws.html"), OIA: fixture("oia.html"), TRANSPORT: fixture("transport.html")}
    every = good(["list", "--limit", "50"], pages)
    meta = every["meta"]
    assert len(every["results"]) == meta["matches"] == meta["documents_read"] == meta["catalogue_total"] == 20 and not meta["partial"]
    assert (meta["latest_data"], meta["oldest_read"]) == ("2026-12-16", "2026-08-25")
    # The printed New Zealand date and the UTC time stamp behind it are the same day.
    stamps = re.findall(r'datetime="([^"]+)"', one + two)
    assert [item["published"] for item in every["results"]] == [datetime.fromisoformat(text).astimezone(common.NZ).date().isoformat() for text in stamps]
    assert good(["list", "--limit", "2"], pages)["meta"]["more_available"]

    # A document with several types is found under each of them and listed once.
    for kind in ("Cabinet paper", "cabinet minute", "Proactive releases", "briefing"):
        assert [item["url"] for item in good(["list", "bylaws", "--type", kind], pages)["results"]].count(BYLAWS) == 1
    oia = good(["list", "--type", "oia"], pages)
    assert len(oia["results"]) == 3 and all("OIA" in item["types"] for item in oia["results"])
    assert len(good(["list", "--topic", "rates capping"], pages)["results"]) == 2
    assert good(["list", "emissions", "trading"], pages)["meta"]["matches"] == 1
    span = good(["list", "--from", "2026-10-28", "--to", "2026-10-28"], {cli.HOME: one, SECOND: two})
    assert len(span["results"]) == 2
    # Dates newer than the first page need only the first page.
    assert good(["list", "--from", "2026-10-05"], {cli.HOME: one})["meta"]["documents_read"] == 10
    code, text = ask(["list", "submarines"], pages, text=True)
    assert code == 0 and "No document matches. Read 20 of 20" in text
    assert good(["list", "submarines"], pages)["results"] == []

    # Lost and odd parts are named, and the rest is still returned.
    lost = good(["list", "--limit", "50"], {cli.HOME: one, SECOND: common.nzfetch.FetchError("timed out")})
    assert lost["meta"]["partial"] and lost["meta"]["skipped_count"] == 10 and len(lost["results"]) == 10
    assert good(["list"], {cli.HOME: one, SECOND: two.replace("of 20", "of 21")})["meta"]["skipped"][0]["reason"].startswith("the catalogue changed")
    odd = one.replace('href="/publications/bylaw-system/"', 'href=""').replace("Published: 02 Nov 2026", "Published: soon")
    found = good(["list", "--limit", "50"], {cli.HOME: odd, SECOND: two})
    assert len(found["results"]) == 19 and found["meta"]["skipped_count"] == 1 and "Bylaw" in found["meta"]["skipped"][0]["text"]
    assert [item["published"] for item in found["results"] if "Transport Network" in item["title"]] == [None]
    assert good(["list", "--from", "2026-09-01"], {cli.HOME: odd, SECOND: two})["meta"]["undated_left_out"] == 1
    bad(["list"], {cli.HOME: one.replace("Displaying 1-10", "Displaying 1-9")}, 6)
    bad(["list"], {cli.HOME: one.replace("document-library-row", "card")}, 6)
    empty = one[:one.index("<ul class=\"document-library-results__list")].replace("Displaying 1-10 of 20", "Displaying 0 of 0") + "</div></main></body></html>"
    assert good(["list"], {cli.HOME: empty})["results"] == []
    code, text = ask(["list"], {cli.HOME: empty}, text=True)
    assert code == 0 and "Read 0 of 0" in text
    bad(["list"], {cli.HOME: one.replace("1-10 of 20", "1-10 of 8")}, 6)
    repeated = good(["list"], {cli.HOME: one, SECOND: one.replace("1-10 of 20", "11-20 of 20")})
    assert repeated["meta"]["partial"] and repeated["meta"]["skipped_count"] == 10
    short = two[:two.rindex('<li class="document-library-row')] + "</ul></div></main></body></html>"
    missing = good(["list"], {cli.HOME: one, SECOND: short.replace("11-20 of 20", "11-19 of 20")})
    assert missing["meta"]["partial"]

    package = good(["document", BYLAWS], pages)["results"][0]
    assert package["published"] == "2026-10-05" and package["reference"] is None and package["file_size"] == "1.7 MB" and len(package["contents"]) == 7
    assert any("ECO-26-MIN-0155" in line for line in package["contents"]) and package["download"].endswith("Proactive-release-of-bylaws-materials.pdf")
    response = good(["document", OIA.rstrip("/")], pages)["results"][0]
    assert response["reference"] == "MCERT2026-011077" and response["types"] == ["OIA"] and response["contents"] == []
    report = good(["document", TRANSPORT], pages)["results"][0]
    assert [link["url"][-4:] for link in report["links"]][0] == ".csv" and "new tab" not in json.dumps(report)
    names = good(["filters"], pages)["results"][0]
    assert len(names["document_types"]) == 17 and len(names["topics"]) == 13 and "Minister's statement of reasons" in names["document_types"]

    bad(["list", "--type", "cabinet"], pages, 2, "Cabinet minute", "Cabinet paper")
    bad(["list", "--topic", "housing"], pages, 2, "Urban development")
    bad(["document", package["download"]], {}, 7, "browser")
    for args in (["document", "https://example.org/publications/x/"], ["document", cli.HOME], ["document", cli.HOME + "?start=10"],
                 ["list", "--limit", "0"], ["list", "--from", "2026-13-01"], ["list", "--from", "2026-12-01", "--to", "2026-11-01"]):
        bad(args, {}, 2)
    check_outages(["list"], cli.HOME)
    check_outages(["filters"], cli.HOME)
    check_outages(["document", OIA], OIA)


if __name__ == "__main__":
    check_fixtures()
    audit = audit_skill(SKILL)
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    raise SystemExit(0 if audit["ok"] else 1)
