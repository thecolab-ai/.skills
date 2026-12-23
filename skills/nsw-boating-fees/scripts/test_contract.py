#!/usr/bin/env python3
"""Offline checks for NSW maritime fee tables and failure modes."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture, fixture, row
from contract_test import audit_skill


def check(args, code=0, source=None, now="2026-12-23T12:00:00+00:00"):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat(now).astimezone(tz)

    source = fixture(args[0]) if source is None else source
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text", side_effect=[source]) as fetch, \
            redirect_stdout(io.StringIO()) as out:
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == actual, (code, actual, data.get("error"))
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] and meta["publisher"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
        assert fetch.call_count == int(code != 2)
    else:
        assert meta["source_url"] == cli.PAGES[args[0]] and meta["paging_complete"]
        assert meta["returned"] == len(data["results"]) and meta["latest_data"] == "2026-07-01"
    return data


def main():
    check_fixture()
    for schedule, keys in cli.TABLES.items():
        page = fixture(schedule)
        args = [schedule]
        result = check(args)
        assert len(result["results"]) == result["meta"]["total"] == sum(len(SAMPLE[k]) for k in keys)
        for key in keys:
            rows = check([schedule, "--table", key])["results"]
            assert [[r["item"], *r["amounts_aud"].values()] for r in rows] == SAMPLE[key]
        for old, new in (("</html>", ""), ("2026-07-01", "2026-07-02"), ("1 July 2026", "1 July 2025"),
                         ("<html>", '<html><a rel="next">'), ("<td>", "<td rowspan=2>"), ("</td>", ""),
                         (row(SAMPLE[keys[0]][1]), ""), ("Pensioner Concession Card", "Unknown")):
            assert old in page
            check(args, 6, page.replace(old, new, 1))
        check(args, 6, "")
        check(args, 6, page + page)
        check(args, now="2027-06-30T13:59:59+00:00")
        check(args, 6, now="2027-06-30T14:00:00+00:00")
        check([schedule, "--table", "unknown"], 2)
    check(["licence", "--table", "length"], 2)
    for old, new in (("$1,047", "$1,47"), ("(incl GST)", ""), ("3.01", "3.02"), ("travel", ""),
                     ("<th>Fee</th><th>Concession", "<th>Concession</th><th>Fee"), ("Maximum fee", "")):
        doc = fixture("registration")
        assert old in doc
        check(["registration"], 6, doc.replace(old, new, 1))
    check(["licence"], 6, fixture("licence").replace("combined fee", "charge"))
    check(["licence"], 4, cli.nzfetch.Blocked("403"))
    check(["registration"], 5, cli.nzfetch.FetchError("timeout"))
    assert check(["licence"], 4, cli.nzfetch.RateLimited("429", retry_after="10"))["error"]["retry_after"] == "10"
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
