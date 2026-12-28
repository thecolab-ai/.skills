#!/usr/bin/env python3
"""Offline fare, time boundary and error tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, S, check_fixture, fixture
from contract_test import audit_skill

PAGE = fixture()


def check(args=(), code=0, source=PAGE, now=NOW, final=cli.URL, human=False):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    reply = source if isinstance(source, Exception) else (source.encode(), "text/html", final)
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch, \
            redirect_stdout(io.StringIO()) as out:
        actual = cli.main(list(args) if human else [*args, "--json"])
    if human:
        assert actual == code
        return out.getvalue()
    data = json.loads(out.getvalue())
    assert code == actual, (code, actual, data.get("error"))
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL and meta["publisher"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
        assert fetch.call_count == int(code != 2)
    else:
        assert meta["total"] == 6 and meta["returned"] == len(data["results"])
        assert meta["paging_complete"] and meta["latest_data"] == "2026-08-03"
    return data


def main():
    check_fixture()
    assert check()["meta"]["returned"] == 6
    for cat in cli.TITLES:
        result = check(["--category", cat])
        row, = result["results"]
        assert row["category"] == cat and row["lines"][:len(S[cat])] == S[cat]
        assert cli.PAUSE in result["meta"]["default_fares"][0]
        assert check(["--category", cli.TITLES[cat]])["results"] == [row]
    for query, category in (("“Single–ūse ticket”", "ticket"), ("Cāsh Ticket", "ticket"),
                            ("NEW CARD", "card"), ("new card fee", "card"), ("‘ādult’", "adult"),
                            ("Tertiary student", "tertiary"), ("school-student", "school")):
        assert check(["--category", query])["results"][0]["category"] == category
    check(["--category", "student"], 2)
    check(code=6, final=cli.URL + "/maintenance")
    links = {"conditions_url": cli.URL + "/conditions",
             "concessions_url": f"https://{cli.HOST}/tickets-and-myway/concessions"}
    linked = PAGE.replace("proof of concession", f'<a href="{links["concessions_url"]}">proof of concession</a>')
    linked = linked.replace("paid trip cap", f'<a href="{links["conditions_url"]}">paid trip cap</a>')
    assert check(source=linked)["meta"].items() >= links.items()
    display = check(source=linked.replace("$3.11", ""), human=True)
    assert all(url in display for url in links.values())
    assert "Skipped 1" in display and cli.TITLES["adult"] in display
    assert "conditions_url" not in check()["meta"]
    for old, new, cat in (("$3.11", "", "adult"), ("$5.11", "$5.111", "ticket"),
                          ("Adult</p>", "Employee</p>", "ticket"), ("$4.44", "$4.4", "adult"),
                          ("Monthly cap", "Daily cap", "adult"), ("$1.51", "", "tertiary"),
                          ("Adult: $6.01", "", "card")):
        assert old in PAGE
        damaged = PAGE.replace(old, new, 1)
        result = check(source=damaged)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped"] == 1 and meta["skipped_rows"] == [cli.TITLES[cat]]
        assert meta["returned"] == 5 and cli.TITLES[cat] in meta["notice"]
        assert all(r["category"] != cat for r in result["results"])
        check(["--category", cat], 6, source=damaged)
    check(code=6, source=PAGE.replace("$", ""))
    # A broken price paragraph must not bypass the shared financial-year check.
    malformed = PAGE.replace("All days and times: $1.51", "")
    assert check(source=malformed)["meta"]["skipped_rows"] == [cli.TITLES["tertiary"]]
    check(code=6, source=malformed.replace("2026-27", "2025-26", 1))
    check(code=6, source=PAGE.replace(S["change"], S["change"] + "</p><p>" + S["change"], 1))
    check(["--category", "missing"], 2)
    check(code=6, source=PAGE + '<a href="?page=2" rel="nofollow next">Next</a>')
    check(code=6, source=PAGE.replace("</html>", '<a href="?page=2">Next</a></html>'))
    for old, new in (("2026-08-03", "2027-01-03"),
                     ("24 December", "25 December"), (S["change"], "changed"),
                     (cli.PAUSE, "resumed"), ("</html>", ""),
                     ("<html>", '<html><a rel="next">'), ("does not apply", "always applies")):
        assert old in PAGE
        check(code=6, source=PAGE.replace(old, new, 1))
    for page in ("", PAGE + PAGE, PAGE.replace("2026-27", "2025-26"), PAGE.replace(cli.PAUSE, "resumed")):
        check(code=6, source=page)
    assert "24 hours" in check(source=PAGE.replace("24 December", "22 December"))["meta"]["notice"]
    june = PAGE.replace("24 December 2026 00:33:35", "30 June 2027 23:55:00")
    check(source=june, now=datetime.fromisoformat("2027-06-30T13:59:59+00:00"))
    check(code=6, source=june, now=datetime.fromisoformat("2027-06-30T14:00:00+00:00"))
    check(code=5, source=cli.nzfetch.FetchError("timeout"))
    check(code=4, source=cli.nzfetch.Blocked("403"))
    assert check(code=4, source=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
