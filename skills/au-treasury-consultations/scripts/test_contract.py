#!/usr/bin/env python3
"""Offline Treasury index, paging, filter and error checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


def invoke(args, replies, expected=0):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli, "fetch", side_effect=replies):
        code = cli.main(["search", *args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_index():
    smoke_test.check_fixture()
    history = "Showing results 1 to 5 of 5" + smoke_test.card("historical") + "</html>"
    blank = history.replace(smoke_test.card("historical"), "").replace("1 to 5 of 5", "0 to 0 of 0")
    invoke([], [blank], expected=6)
    beyond = smoke_test.card("out-of-range")
    invoke(["--page", "1000"], [beyond], expected=6)
    invoke([], [beyond], expected=6)
    invoke([], [blank.replace("</html>", "Results temporarily unavailable</html>")], expected=6)
    invoke([], [blank.replace("of 0", "of 1")], expected=6)
    invoke([], ["<!--" + blank + "--></html>"], expected=6)
    reply = (history.encode(), "text/html", cli.INDEX + "?page=0")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
        assert len(cli.run(["search"])["results"]) == 5
    extra = "<a href='?page=1' rel='next'>Next</a>"
    invoke([], [history.replace("</html>", extra + "</html>")], expected=6)
    data = invoke([], [history])
    nested, encoded, single, reversed_dates, review = data["results"]
    plural = smoke_test.card("closed").replace("/consultation/c2026-825256", "/consultations/c2023-452114")
    assert cli.parse_card(plural)["url"] == cli.ROOT + "/consultations/c2023-452114"
    assert nested["url"] == cli.ROOT + "/consultation/mbr/request-for-information"
    assert nested["warning"] and nested["closes"] == "2018-01-15"
    assert encoded["url"].endswith("roll%25e2%2580%2591over")
    assert single["opens"] == "2012-05-23" and single["closes"] is None
    assert "unknown" in single["warning"]
    assert reversed_dates["opens"] == "2010-12-10" and reversed_dates["closes"] == "2010-01-21"
    assert "reversed" in reversed_dates["warning"]
    assert review["url"].startswith(cli.ROOT + "/review/") and review["closes"] is None
    assert review["published_status"] == "Open" and "unknown" in review["warning"]
    assert invoke(["--status", "open"], [history])["results"] == [review]
    duplicate = history.replace("/consultation/mbr/request-for-information",
                                "/consultation/exposure-draft-fofa-regulations-grandfathering")
    duplicate = duplicate.replace("1 to 5 of 5", "1 to 5 of 6").replace(
        "</html>", '<a href="?page=1" rel="next">Next</a></html>')
    with patch.object(cli, "PAGE_SIZE", 5):
        unique = invoke([], [duplicate])
        assert unique["results"] == [encoded, reversed_dates, review]
        meta = unique["meta"]
        assert meta["partial"] and meta["skipped_count"] == 2 and meta["scanned"] == 5
        assert meta["next_page"] == 2 and meta["total"] == 6 and not meta["paging_complete"]
        assert [s["position"] for s in meta["skipped"]] == [1, 3]
        assert all("grandfathering" in s["url"] for s in meta["skipped"])
        mixed = invoke([], [duplicate.replace("23 May 2012", "24 May 2012")])
        assert mixed["results"] == unique["results"] and mixed["meta"]["skipped_count"] == 2
    for damaged in (history.replace("/consultation/mbr/", "//example.org/"),
                    history.replace("04 December 2017", "05 December 2017"),
                    history.replace(' - <time datetime="2018', ' - <span datetime="2018'),
                    history.replace(">Closed<", ">TBC<", 1)):
        miss = invoke(["unmatched-term"], [damaged], expected=6)
        kept = invoke([], [damaged])
        assert kept["results"] == data["results"][1:]
        meta = kept["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["scanned"] == 5
        assert meta["skipped"][0]["position"] == 1 and not meta["paging_complete"]
        assert miss["meta"]["skipped"] == meta["skipped"] and miss["meta"]["partial"]
        assert miss["meta"]["scanned"] == 5 and miss["meta"]["matches"] == 0
    first = ("Showing results 1 to 1 of 2" + smoke_test.card("open")
             + '<a href="?page=1" rel="next">Next</a></html>')
    last = "Showing results 2 to 2 of 2" + smoke_test.card("closed") + "</html>"
    with patch.object(cli, "PAGE_SIZE", 1):
        for final, code in ((cli.INDEX + "/?page=1", 0), (cli.INDEX, 6), (cli.INDEX + "?page=0", 6),
                            (cli.INDEX + "?page=1&page=2", 6), (cli.ROOT + "/other?page=1", 6)):
            reply = (last.encode(), "text/html", final)
            with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
                result = cli.run(["search", "--page", "2"])
                assert result.get("error", {}).get("code", 0) == code
        data = invoke(["--pages", "2", "--status", "closed", "CGT"], [first, last])
        assert data["meta"]["paging_complete"] and data["meta"]["scanned"] == 2
        assert data["meta"]["matches"] == 1 and data["results"][0]["closes"] == "2026-12-15"
        undated = last.replace(smoke_test.card("closed"), smoke_test.card("undated"))
        mixed = invoke(["--pages", "2"], [first, undated])
        assert mixed["meta"]["paging_complete"] and mixed["meta"]["scanned"] == 2
        older = mixed["results"][1]
        assert older["opens"] is None and older["closes"] is None and "unknown" in older["warning"]
        assert mixed["meta"]["warnings"] and mixed["meta"]["latest_data"] == "2026-12-21"
        alone = invoke(["--page", "2", "--status", "open"], [undated])
        assert "latest_data" not in alone["meta"] and alone["meta"]["warnings"]
        invoke([], [first.replace("<time ", "<span ")], 6)
        data = invoke(["--page", "2"], [last])
        assert data["meta"]["source_url"].endswith("?page=1") and not data["meta"]["paging_complete"]
        data = invoke(["nonexistent"], [first])
        assert data["meta"]["warnings"] and not data["results"] and data["meta"]["next_page"] == 2
        stale = first.replace("2026", "2006").replace("2027", "2007")
        assert "unknown" in invoke([], [stale])["results"][0]["warning"]
        for body in ("", first[:-10], first.replace("1 to 1", "1 to 2"), first.replace("Open", "Closed"),
                     first.replace("2027-02-05", "2027-02-06"), first.replace("datetime=", "missing=")):
            invoke([], [body], 6)
        for bad in ("", beyond, first, last.replace("of 2", "of 3"), last.replace("c2026-825256", "c2026-810866")):
            invoke(["--pages", "2"], [first, bad], 6)
        invoke(["--status", "missing"], [], 2)
        invoke(["--page", "0"], [], 2)
        invoke([], [cli.nzfetch.Blocked("403")], 4)
        invoke([], [cli.nzfetch.FetchError("timeout")], 5)
        invoke([], [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
        invoke([], [first.replace("</html>", "<!-- </html> -->")], 6)
        limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        assert invoke(["--pages", "2"], [first, limited], 4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_index()
        report["checks"].append("Treasury cards, dates, paging, filters and failures")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
