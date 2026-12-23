#!/usr/bin/env python3
"""Test exclusions, family conditions, unreadable species and fetch errors."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ROW, fixture, page
from contract_test import audit_skill

OTHER = "<tr><td><p>Blue fish</p></td><td><p>&nbsp;</p></td></tr>"


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 1, tzinfo=tz)


def check(*args, html=page(ROW + OTHER), expected=0, failure=None):
    with patch.object(cli, "datetime", Fixed), patch.object(cli.nzfetch, "fetch_text", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    assert check("BLUE")["meta"]["returned"] == 2
    row, = check("striped fish")["results"]
    assert row["matching_labels"] == [row["qualification"]] and "excluding" in row["qualification"]
    assert check()["results"][1]["additional_species"] == []
    for term in ["absent", " ", "--invalid"]:
        check(term, expected=2)
    for broken in [ROW.replace("<tr>", '<tr style="text-decoration:line-through">'),
                   ROW.replace("<td>", '<td colspan="2">'), ROW.replace("yellow fish.", ""),
                   ROW.replace("Example", "\ufffd")]:
        meta = check(html=page(OTHER + broken))["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        check("striped", html=page(OTHER + broken), expected=6)
    for label in ["Spring 2029", "West Coast bioregion", "Key species or group"]:
        for tag in ["del", "s", "strike", 'span style="text-decoration:line-through"']:
            removed = f"<{tag}>{label}</{tag.split()[0]}>"
            check(html=page().replace(label, removed), expected=6)
    check(html=page().replace("<table>", '<table style="text-decoration:line-through">'), expected=6)
    for bad in ["", page(""), page()[:-10], page().replace("2029", "2021"), page().replace("Additional species", "Other"),
                page().replace("bioregion", "sea"), page().replace("</html>", '<a rel="next">Next</a></html>')]:
        check(html=bad, expected=6)
    check(expected=4, failure=cli.nzfetch.Blocked("403"))
    check(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
