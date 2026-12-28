"""Offline checks for register discovery and federal party records."""
import json
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = """<html><h1>Register of political parties</h1>
<div id="lastupdate"><strong>Updated:</strong> 18 December 2026</div>
<script>var readFile = $.getJSON("/Parties_and_Representatives/Party_Registration/Registered_parties/files/register-2026-18-12.json", function(json) {});</script>
</html>"""
DATA = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
PARTY, OTHER = DATA["Details"]


def check(data=DATA, args=(), page=PAGE, final=cli.URL, file_url=None):
    def reply(url, **kwargs):
        if url == cli.URL:
            if isinstance(page, Exception):
                raise page
            return page.encode(), "text/html", final
        if isinstance(data, Exception):
            raise data
        return json.dumps(data).encode(), "application/json", file_url or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        return cli.run([*args, "--json"])


def fixtures():
    data = check()
    first, branch, other = data["results"]
    assert data["meta"]["matches"] == 3 and not data["meta"]["partial"]
    assert branch["parent"] == first["name"] and branch["registered"] == "1985-06-13"
    assert first["parliamentary_party"] and other["abbreviation"] is None
    assert check(args=["--search", "alp"])["results"] == [first, branch]
    assert check(args=["--search", "act branch"])["results"] == [branch]
    assert check(args=["--search", "absent"])["error"]["code"] == 2
    for change in ({"abbreviation": []}, {"partyRegisterDate": "1 January 2027"},
                   {"isParliamentaryParty": "false"}, {"id": None}):
        partial = dict(DATA, Details=[PARTY, dict(OTHER, **change)])
        result = check(partial)
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["row"] == 3
        assert result["results"] == [first, branch]
        assert check(partial, args=["--search", "absent"])["error"]["code"] == 6
    partial = check(dict(DATA, Details=[dict(PARTY, branches={}), OTHER]))
    assert partial["meta"]["partial"] and partial["meta"]["branch_warnings"]
    duplicate = check(dict(DATA, Details=[PARTY, OTHER, OTHER]))
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["results"] == [first, branch]
    assert [s["name"] for s in duplicate["meta"]["skipped"]] == [other["name"]] * 2
    broken = check(dict(DATA, Details=[dict(PARTY, nameOfParty=None), OTHER]))
    branch_only, intact = broken["results"]
    assert intact == other and branch_only["is_branch"] and branch_only["parent"] is None
    assert broken["meta"]["skipped_count"] == 1 and broken["meta"]["skipped"][0]["id"] == first["id"]
    damaged = dict(OTHER, isParliamentaryParty="No")
    unreadable = check(dict(DATA, Details=[damaged]))
    assert unreadable["error"]["code"] == 6 and unreadable["meta"]["skipped"][0]["name"] == other["name"]
    assert unreadable["meta"]["skipped_count"] == 1
    with patch.object(cli, "run", return_value=unreadable), patch("sys.stderr", new_callable=StringIO) as err:
        assert cli.main([]) == 6
        assert "Skipped 1 of 1 register entries" in err.getvalue() and other["name"] in err.getvalue()


def register_fields():
    branch = dict(PARTY["branches"][0], nameOfParty="Example (N.S.W. Branch)",
                  logoDataUri=None, electionFundingPayments=False)
    party = dict(PARTY, nameOfParty="The Example (WA)", branches=[branch],
                 logoDataUri="data:image/jpeg;base64,example", electionFundingPayments=True)
    data = dict(DATA, Details=[party, OTHER])
    first, second, third = check(data)["results"]
    assert not first["is_branch"] and second["parent"] == first["name"]
    assert first["registered_logo"] is True and first["wishes_to_receive_election_funding"] is True
    assert second["registered_logo"] is False and second["wishes_to_receive_election_funding"] is False
    assert third["registered_logo"] is None and third["wishes_to_receive_election_funding"] is None
    assert "data:image" not in json.dumps(first)
    with patch.object(cli, "run", return_value=check(data)), patch("sys.stdout", new_callable=StringIO) as out:
        assert cli.main([]) == 0
        assert "Registered logo | No" in out.getvalue() and "Wishes to receive election funding | Yes" in out.getvalue()
    assert check(data, args=["--search", "NSW branch"])["results"] == [second]
    assert check(data, args=["--search", "“Thē Example—WA”"])["results"] == [first, second]
    assert check(data, args=["--search", "(...)"])["error"]["code"] == 2


def branch_search():
    party = dict(PARTY, nameOfParty="Example (N.T.)", branches=[])
    other = dict(OTHER, nameOfParty="Centre Party")
    data = dict(DATA, Details=[party, other])
    first, second = check(data)["results"]
    for query in ("(NT)", "(N.T.)", "N.T.", "“(NT)”"):
        assert check(data, args=["--search", query])["results"] == [first], query
    assert check(data, args=["--search", "nt"])["results"] == [first, second]
    assert check(data, args=["--search", "Example NT"])["results"] == [first]
    assert check(data, args=["--search", "(N)"])["error"]["code"] == 2
    assert check(data, args=["--search", "."])["results"] == [first]


def hostile():
    for value in ({}, dict(DATA, Details=None), dict(DATA, next="page2"), dict(DATA, Info={})):
        assert check(value)["error"]["code"] == 6
    paged = PAGE.replace("</html>", "<link REL = 'alternate NeXt'></html>")
    assert check(page=paged)["error"]["code"] == 6
    for page in ("", PAGE[:-8], PAGE.replace("18 December", "17 December"),
                 PAGE.replace("/Parties_", "//example.org/Parties_")):
        assert check(page=page)["error"]["code"] == 6
    for args in (["--search", " "], ["--unknown"]):
        assert check(args=args)["error"]["code"] == 2
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    error = check(page=missing)["error"]
    assert error["code"] == 4 and "home connection" in error["message"]
    assert check(missing)["error"]["code"] == 6
    assert check(page=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert check(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = check(cli.nzfetch.RateLimited("429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"


def check_empty_listing():
    empty = dict(DATA, Details=[])
    for bad in (empty, dict(empty, next="page2"), dict(empty, Info={})):
        assert check(bad)["error"]["code"] == 6
    assert check(final=cli.URL.rstrip("/"))["results"]
    assert check(final=cli.ROOT)["error"]["code"] == 6
    assert check(file_url=cli.ROOT + "/old.json")["error"]["code"] == 6


if __name__ == "__main__":
    check_empty_listing()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    fixtures()
    register_fields()
    branch_search()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
