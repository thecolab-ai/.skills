#!/usr/bin/env python3
"""Offline coverage, freshness, CLI and failure checks."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, PAGE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=PAGE, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--service", "hop")
    assert data["meta"]["paging_complete"] and data["meta"]["ticket_total"] == 7
    assert data["meta"]["latest_data"] == "2026" and data["meta"]["currency"] == "AUD"
    assert data["results"][0]["route"] == "Wagstaffe – Ettalong Beach"
    assert len(invoke("--service", "Basin")["results"]) == 3
    assert len(invoke("--service", "Ettalong")["results"]) == 4
    invoke("--service", "unknown", expected=2)
    assert not data["meta"].get("warnings")
    # Midnight on New Year's Day in Sydney is still 31 December in UTC.
    rollover = datetime.fromisoformat("2026-12-31T13:00:00+00:00")
    with patch(__name__ + ".NOW", rollover), redirect_stderr(io.StringIO()) as err:
        older = invoke("--service", "hop")
        assert older["results"] == data["results"] and older["meta"]["latest_data"] == "2026"
        warning, = older["meta"]["warnings"]
        assert "2026" in warning and "2027" in warning and warning in err.getvalue()
        with patch.object(cli, "datetime", Clock), patch.object(
                cli.nzfetch, "fetch_text", return_value=PAGE), redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0
        assert warning in out.getvalue() and "$4.20" in out.getvalue()
    for value in ("<del>$4.20</del>", "<span hidden>$4.20</span>", '<s>$4.20</s>',
                  '<span style="display: none">$4.20</span>', "$4.2", "Free", ""):
        page = PAGE.replace("$4.20", value)
        with redirect_stderr(io.StringIO()) as err:
            partial = invoke(page=page)
            meta = partial["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1
            assert meta["skipped_fares"] == ["Ettalong Ferry Service / Hop*"]
            assert meta["ticket_total"] == 7 and meta["matched"] == len(partial["results"]) == 6
            assert "Hop*" in err.getvalue() and all(r["ticket"] != "Hop*" for r in partial["results"])
            assert invoke("--service", "hop", page=page, expected=6)["meta"]["partial"]
    with redirect_stderr(io.StringIO()):
        missing = invoke(page=PAGE.replace("<td><strong>$4.20</strong></td>", ""))
        assert missing["meta"]["skipped_count"] == 1 and len(missing["results"]) == 6
        partial = invoke(page=PAGE.replace("$1.20", "Free"))
        assert partial["meta"]["skipped_count"] == 2 and len(partial["results"]) == 5
    for old, new in (("2026", ""), ("2026", "0000"), ("2026", "2027"), ("2026", "12026"),
                     ("Child age:", ""), ("Hop*", "Trip"),
                     ("Small", "Medium"), ("$8.90", ""), ("Single Ticket", "Return"),
                     ("</table>", ""), ("</html>", ""), ("</html>", '<a rel="next"></a></html>'),
                     ("</html>", "<a rel=next>Next</a></html>"), ("</html>", "<link REL = 'NEXT'></html>")):
        invoke(page=PAGE.replace(old, new), expected=6)
    invoke(page="", expected=6)
    invoke(page=cli.nzfetch.Blocked("403"), expected=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    raise SystemExit(main())
