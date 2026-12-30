#!/usr/bin/env python3
"""Test CHRA fields, legend and detail consistency."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
PAGE, DETAIL = FIX["page"], FIX["detail"]


def check(replies, code=0, args=("accessible", "--detail")):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=replies), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.INDEX
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] and meta["paging_complete"] is None
    return data


def check_fixtures():
    import re
    blank = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    check([blank], 6)
    check([blank.replace("</html>", "Maintenance</html>")], 6)
    check([PAGE.replace("</html>", "<a rel='next'>Next</a></html>")], 6)
    data = check([PAGE, DETAIL])
    row, = data["results"]
    assert row["provider_number"] == "RA002" and row["registration_date"] == "2014-04-14"
    assert row["nzbn"] == "9429031543453" and row["operating_locations"].endswith("Canterbury")
    assert row["registration_status"] == "Registered" and data["meta"]["total"] is None
    assert row["performance_standards"] == dict.fromkeys(cli.STANDARDS, "Compliant")
    entity = ('<span class="register-detail-page__detail-label">Entity Type:</span>'
              '<span class="register-detail-page__detail-value">Discretionary Trust</span>'
              '<span class="register-detail-page__detail-label">Legal Entity Registration Number:</span>'
              '<span class="register-detail-page__detail-value">0123456</span>')
    both = DETAIL.replace("</html>", entity + "</html>")
    record, = check([PAGE, both])["results"]
    assert record["nzbn"] == row["nzbn"] and record["legal_entity_registration_number"] == "0123456"
    no_nzbn = re.sub(r'<span [^>]+>NZBN Number:</span>\s*<span [^>]+>\d+</span>', "", both)
    record, = check([PAGE, no_nzbn])["results"]
    assert record["nzbn"] is None and record["entity_type"] == "Discretionary Trust"
    assert record["provider_number"] == "RA002" and record["legal_entity_registration_number"] == "0123456"
    check([PAGE, both.replace("9429031543453", "123")], 6)
    for label in ("NZBN:", " NZBN Number:", "NZBN Number :"):
        check([PAGE, both.replace("NZBN Number:", label).replace("9429031543453", "123")], 6)
    conflicting = ('<span class="register-detail-page__detail-label">NZBN:</span>'
                   '<span class="register-detail-page__detail-value">123</span>')
    check([PAGE, both.replace("</html>", conflicting + "</html>")], 6)
    check([PAGE, no_nzbn.replace("0123456", "Pending")], 6)
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[PAGE, no_nzbn]), redirect_stdout(out):
        assert cli.main(["accessible", "--detail"]) == 0
    assert "NZBN not listed" in out.getvalue() and "Legal entity registration number 0123456" in out.getvalue()
    for label, month in (("Sept", "09"), ("Sep", "09"), ("September", "09"),
                         ("June", "06"), ("July", "07"), ("Dec", "12")):
        record = check([PAGE, DETAIL.replace("14 Apr 2014", f"18 {label} 2026")])
        assert record["results"][0]["registration_date"] == f"2026-{month}-18"
    for stamp in ("31 Sept 2026", "18 Se 2026", "18 Sept 2999"):
        check([PAGE, DETAIL.replace("14 Apr 2014", stamp)], 6)
    start, body = PAGE.split("<tbody>")
    changed = start + "<tbody>" + body.replace("icon-registry-compliant", "icon-registry-non-compliant", 1)
    result = check([changed.replace("Accessible", "Āccessible")], args=["accessible"])
    assert result["results"][0]["performance_standards"]["Governance"] == "Non-compliant"
    extra = body.split("</tbody>")[0]
    changed_row = extra.replace("Accessible", "Other").replace('class="registry__row"', "hidden")
    partial = check([PAGE.replace("</tbody>", changed_row + "</tbody>")], args=["accessible"])
    assert partial["meta"]["skipped_count"] == 1
    assert partial["meta"]["skipped"][0]["organisation"].startswith("Other")
    unreadable = extra.replace("Accessible", "Other").replace("Registered", "\ufffd")
    partial = check([PAGE.replace("</tbody>", unreadable + "</tbody>")], args=["accessible"])
    assert partial["meta"]["skipped_count"] == 1
    check([PAGE.replace("Compliant", "\ufffd", 1)], 6)
    broken = extra.replace("Accessible", "Other").replace("accessible-", "second-").replace("cell-title", "changed")
    check([PAGE.replace("</tbody>", broken + "</tbody>")], 6, ["other"])
    partial = check([PAGE.replace("</tbody>", broken + "</tbody>"), DETAIL])
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert partial["meta"]["displayed_register_rows"] == 2 and partial["meta"]["skipped"][0]["position"] == 2
    assert partial["results"][0]["provider_number"] == "RA002"
    check([PAGE.replace("</tbody>", extra + "</tbody>")], 6)
    check([PAGE.replace("</tbody>", extra.replace("accessible-", "second-") + "</tbody>")], 2)
    for a, b in (("Management", "Other"), ("icon-registry-compliant", "icon-registry-new"),
                 ("Registered", "Suspended"), ("</html>", ""), ("registry__row", "unknown"),
                 ("<td>", "<th>"), ("cell-title", "name")):
        check([PAGE.replace(a, b, 1)], 6)
    for a, b in (("2014", "2999"), ("9429031543453", "0"), ("Registered", "Suspended"),
                 ("Accessible", "Another"), ("Operating locations", "Locations")):
        check([PAGE, DETAIL.replace(a, b)], 6)
    check([""], 6)
    check([PAGE], 2, ["Unknown name"])
    check([], 2, [" "])
    check([], 2, ["A", "--page", "2"])
    check([PAGE.replace("</html>", '<a href="/page/2" rel="nofollow next">Next</a></html>')],
          6, ["accessible"])
    check([cli.nzfetch.Blocked("blocked")], 4)
    check([PAGE, cli.nzfetch.FetchError("unavailable")], 5)
    assert check([cli.nzfetch.RateLimited("429", retry_after="45")], 4)["retry_after"] == "45"


def check_redirects():
    url = cli.INDEX
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "/")):
        assert cli.fetch_text(url) == body.decode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "?page=2")):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("CHRA standards, detail consistency, dates and errors")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
