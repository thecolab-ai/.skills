#!/usr/bin/env python3
"""Offline Massey accommodation checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code=0, *args):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]) as fetch, redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)):
        assert cli.main([*(args or ["manawatu"]), "--json"]) == code, out.getvalue()
    if fetch.called:
        assert fetch.call_args.kwargs["allowed_hosts"] == {"www.massey.ac.nz"}
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke(SAMPLE.replace("</html>", "<a rel='nofollow next' href='?start=25'>Next</a></html>"), 6)
    check_fixture()
    data = invoke(SAMPLE, 0, "manawatu", "--hall", "eGmont")
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["walk"] == "0 minutes"
    assert invoke(SAMPLE, 0, "Manawatū")["results"] == invoke(SAMPLE)["results"]
    row = data["results"][0]
    assert row["ideal_for"] == "Students aged 18 to 24" and row["housing_style"] == "Hall community"
    assert row["hall_community"] == "Shared Pod Single rooms" and row["room_size"] is None
    # Change just the comparison row heading.
    rooms = SAMPLE.replace('> </span> <span> Hall community', '> </span> <span> Room size')
    assert invoke(rooms)["results"][0]["room_size"] == "Single rooms"
    grouped = SAMPLE.replace("McHardy Hall", "Tree Halls: Mataī, Miro, Tawa &amp; Tōtara Hall")
    for query in ("Matai Hall", "‘Miro’–Hall", "Tawa and Totara"):
        result = invoke(grouped, 0, "Palmerston North", "--hall", query)
        assert result["meta"]["campus"] == "manawatu" and len(result["results"]) == 1
        assert result["results"][0]["hall"].startswith("Tree Halls:")
    invoke(grouped, 2, "manawatu", "--hall", "Miro Apartments")
    for title, query in (("Pūkeko and Tūī halls", "Pukeko Hall"), ("Kairanga &amp; Rotary Courts", "Kairanga Court"),
                         ("Matipo, Tītoki and Tānekaha apartments", "Titoki apartment")):
        result = invoke(SAMPLE.replace("McHardy Hall", title), 0, "manawatu", "--hall", query)
        assert result["results"][0]["beds"] == 52
    gap = SAMPLE.replace('<td class="table__td"> <span aria-hidden="true" class="table__fake-th">'
                         ' McHardy Hall </span> <span> 52 </span> </td>', "")
    remaining = invoke(gap)
    assert remaining["meta"]["skipped_count"] == 1 and remaining["results"] == [row]
    # One missing column does not explain the two remaining bed labels being reversed.
    crossed = SAMPLE.replace("Egmont Court </th>", "Egmont Court </th><th>Other Hall</th>")
    crossed = crossed.replace("McHardy Hall </span> <span> 52", "Egmont Court </span> <span> 52")
    crossed = crossed.replace("Egmont Court </span> <span> 94", "McHardy Hall </span> <span> 94")
    invoke(crossed, 6, "manawatu", "--hall", "Egmont")
    invoke(SAMPLE.replace("</html>", "Service unavailable</html>"), 6, "manawatu", "--hall", "missing")
    with redirect_stdout(io.StringIO()) as out:
        cli.render(remaining["meta"], remaining["results"])
    assert "Ideal for | Students aged 18 to 24" in out.getvalue() and "1 skipped" in out.getvalue()
    invoke(None, 2, "missing")
    invoke(None, 2, "manawatu", "--hall", " ")
    invoke(SAMPLE, 2, "manawatu", "--hall", "absent")
    assert "Past fee year" in invoke(SAMPLE.replace("2027", "2024"))["meta"]["cost_note"]
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("2027", "2029"), SAMPLE.replace("* Full year", "Unknown"),
                SAMPLE.replace("Full year cost", "Monthly cost"), SAMPLE.replace("palmerston", "wellington"),
                SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(bad, 6)
    for replacement in ("", "TBC", "<del>$12,200</del>", "$0", '<s>$12,200</s>'):
        bad = SAMPLE.replace("$12,200", replacement)
        data = invoke(bad)
        assert data["meta"]["partial"] and "McHardy" in data["meta"]["skipped"][0]
        assert [r["hall"] for r in data["results"]] == ["Egmont Court"]
        invoke(bad, 6, "manawatu", "--hall", "mchardy")
    bad = SAMPLE.replace("McHardy Hall </span> <span> $12,200", "Wrong </span> <span> $12,200")
    assert invoke(bad)["meta"]["verified"] == 1
    data = invoke(SAMPLE.replace("27 June 2027", "27 June 2025"))
    assert data["meta"]["partial"] and len(data["meta"]["campus_terms"]) == 1
    assert invoke(SAMPLE.replace("<ul>", "<ul hidden>"))["meta"]["payment_options"] is None
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="60"), 4)
    assert limited["error"]["retry_after"] == "60"


def check_redirects():
    url = cli.ROOT + cli.CAMPUSES["manawatu"] + "/"
    equivalent = url.replace("%C5%AB", "%c5%ab")
    body = SAMPLE.replace(url, equivalent)
    for final, code in ((equivalent, 0), (cli.ROOT, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final)), \
                redirect_stdout(io.StringIO()), patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)):
            assert cli.main(["manawatu", "--json"]) == code


if __name__ == "__main__":
    check_redirects()
    import re
    table, rest = SAMPLE.split("</table>", 1)
    empty = re.sub(r"(</th>|</td>).*?</tr>", r"\1</tr>", table) + "</table>" + rest
    data = invoke(empty)
    assert data["results"] == [] and data["meta"]["total"] is None
    assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
    assert "Hall comparison" in data["meta"]["skipped"]
    invoke(empty.replace("Occupancydates", "Otherdates").replace("Paymentoptions", "Otheroptions"), 6)
    assert data["meta"]["campus_terms"] and data["meta"]["payment_options"]
    invoke(empty.replace("</html>", "Service unavailable</html>"), 6)
    invoke(table.replace("<th> McHardy Hall </th><th> Egmont Court </th>", "") + "</table>" + rest, 6)
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    assert invoke(SAMPLE, 0, "manawatu", "--hall", "Ēgmōnt")["meta"]["returned"] == 1
    checks()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
