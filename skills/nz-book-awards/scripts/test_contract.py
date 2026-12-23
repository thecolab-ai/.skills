#!/usr/bin/env python3
"""Offline book award, filtering and failure checks."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/award.json").read_text(encoding="utf-8"))
URL = cli.ROOT + cli.SERIES["adult"][0]


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "text/html", URL)
        result = cli.main(["adult", *args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] == URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def page(archive):
    fragment = json.dumps([1, json.dumps(archive, separators=(",", ":"))])
    return f"<button>2009</button><script>self.__next_f.push({fragment})</script></html>"


def check_fixture():
    data = invoke(0, page(SAMPLE), "--query", "LISTENER")
    row, = data["results"]
    assert row["entry"] == "The Listener" and row["award_year"] == 2009 and row["publisher"] is None
    assert row["credits"] is None and data["meta"]["latest_data"] == "2009"
    archive = deepcopy(SAMPLE)
    group = archive["allEventGroups"][0]
    entry = group["entries"][0]
    group["entries"].append(dict(entry, _id="example", prizeTitle="Second prize"))
    other = deepcopy(group)
    other["title"] = "Example awards"
    other["_id"] = "other"
    other["entries"] = [dict(entry, _id="book", credits="by Example", bookTitle="Kōrero",
                             event=dict(entry["event"], title=other["title"], _id="other"), publishYear="2008")]
    archive["allEventGroups"].append(other)
    rows = invoke(0, page(archive), "--year", "2009")["results"]
    assert len(rows) == 3 and rows[0]["entry"] == rows[1]["entry"] and rows[0]["prize"] != rows[1]["prize"]
    found, = invoke(0, page(archive), "--query", "korero")["results"]
    assert found["publication_year"] == "2008" and found["award_year"] == 2009
    group["entries"].append(entry)
    invoke(6, page(archive))


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    for flag, value in (("--query", " "), ("--query", "absent"), ("--year", "2015")):
        invoke(2, page(SAMPLE), flag, value)
    invoke(6, "")
    for old, new in (("</html>", ""), ("</html>", '<a rel="next">Next</a></html>'),
                     ("bookTitle", "newTitle"), ("2009", "2099"), ("2009</button>", "2010</button>"),
                     ("past-winners", "wrong-archive"), ("allEventGroups", "someEvents")):
        invoke(6, page(SAMPLE).replace(old, new))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] multiple prizes and events per year, missing years, changed and blocked pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
