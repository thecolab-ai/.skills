#!/usr/bin/env python3
"""Check reduced register data, missing fields, clock parsing and failures."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/register.html").read_text(encoding="utf-8")


def run(args=(), code=0, source=PAGE, total=3, final=cli.URL):
    response = source if isinstance(source, Exception) else (source.encode(), "text/html", final)
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]), redirect_stdout(output):
        clock.now.return_value = datetime(2026, 12, 24)
        assert cli.main([*args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert "omitted-" not in output.getvalue()
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["total"] == total and data["meta"]["paging_complete"]
        assert data["meta"]["matched"] == len(data["results"])
    return data


def checks():
    page = PAGE.split("<tbody>")[0] + "<tbody></tbody>" + PAGE.split("</tbody>")[1]
    empty = run(source=page, total=0)
    assert empty["results"] == [] and "No dogs listed" in empty["meta"]["note"]
    assert run(["--colour", "tān"])["results"] == run(["--colour", "tan"])["results"]
    run(code=6, source=page.replace("<tbody>", "<tbody>Maintenance"))
    run(code=6, source=page.replace("</html>", "<p>Register temporarily unavailable</p></html>"))
    run(code=6, final=cli.URL.split("&")[0])
    run(code=6, final=cli.URL.replace("ImpoundedDogsList", "other"))
    base, params = cli.URL.split("?")
    run(final=base + "?" + "&".join(reversed(params.split("&"))))
    m = run(["--breed", "mastiff", "--colour", "BLACK"])
    assert [r["impound_id"] for r in m["results"]] == ["10001", "10002"]
    assert m["results"][0]["age"] is None and m["results"][0]["desexed"] is None
    assert m["meta"]["latest_data"] == "2026-12-18T12:00"
    dog, = run(["--colour", "tan"])["results"]
    assert dog["colour"] == "Black & Tan" and dog["desexed"] == "NO"
    assert run(source=PAGE.replace("12:00p.m.", "12:00a.m."))["meta"]["latest_data"].endswith("T00:00")
    run(["--breed", "unknown"], 2)
    run(["--colour", " "], 2)
    for bad in ("", PAGE[:-12],
                PAGE.replace("2026", "2027"), PAGE.replace("Colour", "Other"),
                PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        run(code=6, source=bad)
    run(code=4, source=cli.nzfetch.Blocked("403"))
    run(code=5, source=cli.nzfetch.FetchError("timeout"))
    err = run(code=4, source=cli.nzfetch.RateLimited("429", retry_after="30"))
    assert err["error"]["retry_after"] == "30"


def check_matching_and_skips():
    import smoke_test
    empty_page = PAGE.split("<tbody>")[0] + "<tbody></tbody></table></html>"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty_page.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert smoke_test.main() == 0
    assert "[PASS] live" in out.getvalue() and "0 listings" in out.getvalue()
    for colour in ("black / tan", "Black and Tān", "black–tan", "black & tan"):
        dog, = run(["--colour", colour, "--breed", "Hūntaway–cross"])["results"]
        assert dog["impound_id"] == "10003" and dog["colour"] == "Black & Tan"
    cross = PAGE.replace("HUNTAWAY X", "Huntaway/Cross").replace("Black &amp; Tan", "Black / Tan")
    assert run(["--breed", "huntaway x", "--colour", "black and tan"], source=cross)["meta"]["matched"] == 1
    boxer = PAGE.replace("MASTIFF X", "BOXER").replace("<tr>", '<tr class="listing">')
    assert run(["--breed", "cross"], source=boxer)["meta"]["matched"] == 1
    assert run(["--sex", "male"])["meta"]["matched"] == 1
    assert run(["--sex", "FEMALE", "--impound-id", "10002"])["results"][0]["impound_id"] == "10002"
    for args in (["--sex", "m"], ["--impound-id", "1000"], ["--impound-id", "10002", "--sex", "male"],
                 ["--impound-id", "1.1"], ["--colour", " ’ "]):
        run(args, 2)
    for bad in (PAGE.replace("p.m.", ""), PAGE.replace(">MALE<", ">X<"),
                PAGE.replace("<td>NO</td>", ""), PAGE.replace("2026-12-18", "2099-12-18")):
        data = run(source=bad)
        m = data["meta"]
        assert [r["impound_id"] for r in data["results"]] == ["10001", "10002"]
        assert m["partial"] and m["skipped_count"] == 1 and "10003" in m["skipped"][0]
        assert m["latest_data"] == "2026-12-15T10:50"
        assert run(["--breed", "huntaway"], 6, source=bad)["meta"]["skipped_count"] == 1
    repeated = run(source=PAGE.replace("10002", "10001"))
    assert repeated["meta"]["skipped_count"] == 2 and repeated["results"][0]["impound_id"] == "10003"
    assert run(source=PAGE.replace("<td>Black</td>", ""))["meta"]["skipped_count"] == 2
    run(code=6, source=PAGE.replace("<td>", "<th>"))
    empty = PAGE.split("<tbody>")[0] + "<tbody></tbody></table><p>Service error</p></html>"
    run(code=6, source=empty)
    run(code=6, source=empty.replace("<p>Service error</p>", "").replace("</thead>", ""))
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "10003" in out.getvalue() and "omitted-" not in out.getvalue()
    assert "latest verified intake" in out.getvalue()


def check_literal_filters():
    published = PAGE.replace("Black &amp; Tan", "black and tan")
    for query in ("black an", "and", "black & tān"):
        assert run(["--colour", query], source=published)["meta"]["matched"] == 1
    assert run(["--colour", "&"])["meta"]["matched"] == 1
    run(["--colour", "/"], 2)


def check_duplicate_id_cell():
    page = PAGE.replace("<td>10002</td>", '<td class="id">10001</td>')
    data = run(source=page)
    assert [r["impound_id"] for r in data["results"]] == ["10003"]
    assert data["meta"]["skipped"] == ["row 1 (ID 10001)", "row 2 (ID 10001)"]


if __name__ == "__main__":
    check_literal_filters()
    check_duplicate_id_cell()
    check_matching_and_skips()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
