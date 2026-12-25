#!/usr/bin/env python3
"""Exercise trimmed YHA markup with invented property details."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "listing.html").read_text()
HOSTEL = (FIX / "hostel.html").read_text()
TABLE = HOSTEL[HOSTEL.index("<table>"):HOSTEL.index("</table>")+8]
DETAIL = HOSTEL.replace("</html>", TABLE + "</html>")
SECOND = PAGE[PAGE.index('<div class="hostelListingTile '):PAGE.index("</html>")].replace(
    "example", "other").replace("Example", "Other")


def run(code, *args, page=PAGE, detail=DETAIL):
    with patch.object(cli, "fetch", side_effect=[page, detail]) as fetch:
        data = cli.lookup(["--state", "qld", *args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code == 2:
        assert fetch.call_count <= 1
    return data


def fixtures():
    assert run(0, "--query", "BEACH")["results"][0]["hostel"] == "example"
    choice = ("--hostel", "example")
    d, = run(0, *choice)["results"]
    assert d["property"] == "Coming 2027" and d["check_in"].endswith("(ask about late arrivals)")
    assert d["reception"] == "8am-10am & 2pm-6pm" and d["address"] == "1 Sample St Beach"
    assert d["facilities"] == ["Kitchen", "Laundry"] and d["state_postcode"] == "QLD, 4000"
    mode = DETAIL.replace("</html>", '<h2 class="mode-heading">Facilities</h2>'
                          '<div data-block="ModeAmenityBlock"><span class="mode-amenity__label">'
                          'Lockers</span></div></html>').replace("<h3", "<div")
    assert run(0, *choice, detail=mode)["results"][0]["facilities"] == ["Lockers"]
    for args in (("--state", "bogus"), ("--query", " "), ("--query", "absent"), ("--page", "2"),
                 ("--hostel", "../example"), ("--hostel", "absent")):
        run(2, *args)
    for wrapper in ("<!--{}-->", "<div hidden>{}</div>", '<div style="display:none">{}</div>',
                    '<div aria-hidden="true">{}</div>', "<template>{}</template>"):
        only, = run(0, page=PAGE.replace("</html>", wrapper.format(SECOND) + "</html>"))["results"]
        assert only["hostel"] == "example"
    run(6, *choice, detail=DETAIL.replace("<table>", "<table hidden>"))
    run(6, *choice, detail=DETAIL.replace(TABLE, "<!--" + TABLE + "-->"))
    for old, new in (("YHA Example", "&#xFFFD;"), ("/example/", "/wrong/"), ("Beach", "\ufffd"),
                     ("<h3 class=", "<h3 hidden class="), ("Details</a>", "Changed</a>")):
        bad = PAGE.replace(old, new, 1).replace("</html>", SECOND + "</html>")
        result = run(0, page=bad)
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["position"] == 1
        assert result["results"][0]["hostel"] == "other"
        run(6, *choice, page=bad)
    for old, new in (("YHA Example", "Other"), ("until 10am", "until 9am"), ("Check in:", "Check in time:"),
                     ("Kitchen", "&#xFFFD;"), ("8am", "<del>7am</del>"), ("<tr>", "<tr hidden>"),
                     ("4000", "4200"), ("Coming 2027", ""), ("/example/", "/wrong/")):
        run(6, *choice, detail=DETAIL.replace(old, new, 1))
    for page in ("", PAGE[:-12], PAGE.replace("</html>", "Load more</html>"),
                 PAGE.replace("</html>", '<noscript><a href="/hostels/qld/2">Next</a></noscript></html>'),
                 PAGE.replace("</html>", '<a href="/hostels/qld/2"><span>Next</span></a></html>')):
        run(6, page=page)
    hidden_copy = '<div class="location-page-tab hidden">' + TABLE.replace("until 10am", "until noon") + '</div>'
    single = HOSTEL.replace("</html>", hidden_copy + "</html>")
    assert run(0, *choice, detail=single)["results"][0]["check_out"] == "until 10am"
    run(4, page=cli.nzfetch.Blocked("403"))
    run(5, *choice, detail=cli.nzfetch.FetchError("timeout"))
    assert run(4, page=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
