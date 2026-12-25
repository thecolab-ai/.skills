#!/usr/bin/env python3
"""Exercise incomplete sailings, shifted cells and conflicting products."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    page = fixture()
    route = "coromandel"
    check(None, 2, "ferry")
    data = check(page, 0, "COROMANDEL")
    rows, meta = data["results"], data["meta"]
    assert rows[1]["Coromandel Departure"] == rows[-1]["Man O' War Arrival"] == "not available"
    assert rows[2]["Auckland Arrival"] == "6:00pm"
    assert len(rows) == meta["total"] == 5 and meta["paging_complete"]
    assert meta["return_fares"][-1]["return_price"] == "$25"
    assert meta["latest_data"] is None and "same-day" in meta["warnings"][-1]
    check(page, 6, "rotoroa")
    for before, after in (("Oct - April", "2020"), ("$10", "$20"), ("Child", "Youth"),
                          ("Friday express", "Friday"), ("8:20am", "8:60am"), ("Adult", "Senior"),
                          ("Coromandel Arrival", "Port"), ("not available", "1:30pm"),
                          ("3:00pm", ""), ("same-day", ""), ("$25", "$26"), ("<tr>", "<th>")):
        assert before in page
        check(page.replace(before, after, 1), 6, route)
    for bad in ("", page[:-10], page + page, page.replace("</html>", '<a rel="next">Next</a></html>'),
                page.replace("</html>", '<a href="?p=2">Next</a></html>'),
                page.replace("</html>", '<script></script ><a rel="next" href="?page=2">2</a><script></script></html>')):
        check(bad, 6, route)
    ports = ("Paihia", "Russell", "Otehei Bay")
    times = "From September " + "".join(f"Departs {p}: 9am | 10:00am* | 2:00pm | 4:00pm | 5:00pm " for p in ports)
    times += "**Limited departures and availability at this time"
    try:
        cli.bay(times)
        raise AssertionError("Incomplete time accepted")
    except ValueError:
        pass
    assert cli.bay(times.replace("9am", "9:00am"))[0][1]["departures"][1] == "10:00am*"
    gulf = (" Departs Auckland: 8:00am | via Gulf Harbour: 9:00am | Arrives Tiritiri Matangi Island: 9:30am "
            "Departs Tiritiri Matangi Island: 3:00pm | via Gulf Harbour: 3:30pm | Arrives Auckland: 4:30pm")
    assert cli.via_gulf("Wednesday - Friday" + gulf + " Saturday, Sunday & Public Holidays" + gulf)[1][
        "via Gulf Harbour inbound"] == "3:30pm"
    check(cli.nzfetch.Blocked("403"), 4, route)
    check(cli.nzfetch.FetchError("timeout"), 5, route)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4, route)["error"]["retry_after"] == "120"
if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["tables","fare labels","stops","outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
