#!/usr/bin/env python3
"""Check a trimmed RNZB show and visible session offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
NODE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
SHOW = ("show", NODE["slug"])


def page(body, data):
    raw = json.dumps({"props": {"pageProps": {"__TEMPLATE_QUERY_DATA__": data}}})
    return f'{body}<script id="__NEXT_DATA__">{raw}</script></html>'


LIST = page('<a href="/show/alice-in-wonderland">Details</a>', {"shows": {"edges": [{"node": NODE}]}})
DETAIL = page("Wellington St James Theatre Sat 30 Oct 2027 1:30 pm", {"show": NODE})


def invoke(code, response, *args, final=None):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime(2027, 11, 1, tzinfo=cli.nztime.NZ)):
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", final or url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    show, = invoke(0, LIST, "list")["results"]
    assert show["slug"] == SHOW[1] and not show["past_date"]
    row, = invoke(0, DETAIL, *SHOW, "--city", "wellington")["results"]
    assert row["start_nz"] == "2027-10-30T13:30:00+13:00" and row["past_date"]
    assert row["accessibility_labels"] == ["Audio Description available"]
    assert cli.clock("2027-04-15T19:30:00+00:00").isoformat().endswith("+12:00")
    row, = invoke(0, DETAIL.replace("false", "true"), *SHOW)["results"]
    assert row["marked_sold_out"] and row["cancelled"]


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_partial()
    invoke(2, DETAIL, *SHOW, "--city", "Unknown")
    invoke(2, DETAIL, "show", "missing")
    invoke(2, DETAIL, "show", "../invalid")
    invoke(2, LIST, "list", "--page", "2")
    invoke(6, '<link rel = "alternate next" href="?page=2">' + LIST, "list")
    invoke(6, "<!--" + LIST + "-->", "list")
    invoke(6, LIST.replace("edges", "results"), "list")
    for bad in ("", DETAIL[:-10], DETAIL.replace("nodes", "items"), DETAIL.replace("1:30 pm", "1:30 am"),
                DETAIL.replace("13:30", "14:30"), DETAIL.replace("false", "null"),
                DETAIL.replace("Sat 30", "Fri 29"), '<a rel="next">' + DETAIL):
        invoke(6, bad, *SHOW)
    invoke(4, cli.nzfetch.Blocked("403"), *SHOW)
    invoke(5, cli.nzfetch.FetchError("unavailable"), "list")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "list")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] NZ times, visible dates, flags, filters, changed pages and failures")
    return 0


def check_partial():
    item, = NODE["showSessions"]["sessions"]["nodes"]
    options = dict(item["sessionOptions"], extras=["Q&amp;A Session"], optionalField="Workshop",
                   optionalFieldTooltip="Starts at noon")
    good = dict(item, sessionOptions=options)
    bad = dict(item, sessionOptions=dict(options, date="2027-10-30T19:30:00+00:00", soldOut=None))
    node = dict(NODE, showSessions={"sessions": {"nodes": [bad, good], "totalCount": 2}})
    body = "Wellington St James Theatre Sat 30 Oct 2027 1:30 pm Sat 30 Oct 2027 7:30 pm"
    mixed = page(body, {"show": node})
    data = invoke(0, mixed, *SHOW)
    row, = data["results"]
    assert row["extras"] == ["Q&A Session"] and row["activity"] == "Workshop"
    assert row["activity_details"] == "Starts at noon" and data["meta"]["partial"]
    assert data["meta"]["skipped"] == ["session 1 (2027-10-30T19:30)"]
    assert data["meta"]["skipped_count"] == 1 and data["meta"]["total"] == 2
    invoke(6, mixed, *SHOW, "--city", "Unknown")
    invoke(6, mixed.replace("1:30 pm", "1:30 am"), *SHOW)
    invoke(6, DETAIL.replace(
        "Wellington St James Theatre", "Wellington another venue St James Theatre"), *SHOW)
    other = {"node": {"locationOptions": {"city": "Napier"}, "title": "Municipal Theatre"}}
    evening = dict(item, sessionOptions=dict(options, date="2027-10-30T19:30:00+00:00", location=other))
    tour = dict(NODE, showSessions={"sessions": {"nodes": [good, evening]}})
    swapped = ("<h2>Wellington St James Theatre</h2>Sat 30 Oct 2027 7:30 pm "
               "<h2>Napier Municipal Theatre</h2>Sat 30 Oct 2027 1:30 pm")
    invoke(6, page(swapped, {"show": tour}), *SHOW)
    ordered = ("<h2>Wellington St James Theatre</h2>Sat 30 Oct 2027 1:30 pm "
               "<h2>Napier Municipal Theatre</h2>Sat 30 Oct 2027 7:30 pm")
    assert len(invoke(0, page(ordered, {"show": tour}), *SHOW)["results"]) == 2
    conflict = dict(item, sessionOptions=dict(options, cancelled=True))
    tour["showSessions"]["sessions"]["nodes"].append(conflict)
    data = invoke(0, page(ordered, {"show": tour}), *SHOW)
    assert data["meta"]["skipped_count"] == 2 and [r["city"] for r in data["results"]] == ["Napier"]
    invoke(6, page(ordered, {"show": tour}), *SHOW, "--city", "Wellington")
    damaged = DETAIL.replace('"accessibility":', '"extras": {}, "optionalField": 123, "accessibility":')
    data = invoke(0, damaged, *SHOW)
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 0
    row, = data["results"]
    assert row["start_nz"] == "2027-10-30T13:30:00+13:00"
    assert row["unknown"] == ["extras", "activity"]
    links = '<a href="/show/alice-in-wonderland"></a><a href="/show/other"></a>'
    edges = [{"node": NODE}, {"node": {"slug": "other"}}]
    data = invoke(0, page(links, {"shows": {"edges": edges}}), "list")
    assert data["meta"]["skipped"] == ["show 2 (other)"] and len(data["results"]) == 1
    edges.extend([{"node": dict(NODE, slug="other")}] * 2)
    data = invoke(0, page(links, {"shows": {"edges": edges}}), "list")
    assert data["meta"]["skipped_count"] == 3 and data["results"][0]["slug"] == SHOW[1]


def check_empty():
    for body in ("", "Unavailable"):
        invoke(6, page(body, {"shows": {"edges": []}}), "list")
    invoke(6, page("", {"shows": {"edges": [], "totalCount": 1}}), "list")
    zero = {"shows": {"edges": [], "totalCount": 0}}
    assert invoke(0, page("", zero), "list")["results"] == []
    invoke(6, page("Scheduled maintenance", zero), "list")
    invoke(6, page("Unavailable", zero), "list")
    invoke(6, page("", dict(zero, errors=[{"message": "Failed"}])), "list")
    invoke(6, LIST.replace('"edges":', '"totalCount": 2, "edges":'), "list")
    invoke(6, DETAIL.replace('"nodes":', '"totalCount": 2, "nodes":'), *SHOW)
    node = dict(NODE, showSessions={"sessions": {"nodes": []}})
    invoke(6, page("Wellington", {"show": node}), *SHOW)
    node["showSessions"]["sessions"]["totalCount"] = 0
    data = invoke(0, page("Wellington", {"show": node}), *SHOW, "--city", "Wellington")
    assert data["meta"]["total"] == 0 and "unknown" in data["meta"]["warning"]
    invoke(6, DETAIL, *SHOW, final=cli.URL)
    invoke(0, DETAIL, *SHOW, final=cli.URL + "show/" + NODE["slug"] + "/")


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    raise SystemExit(main())
