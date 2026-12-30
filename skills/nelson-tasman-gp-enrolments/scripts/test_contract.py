#!/usr/bin/env python3
"""Offline tests for visibility, mismatched practices, charges and failures."""
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill
from smoke_test import DIRECTORY, FEES, fixture


def invoke(code, args=(), directory=DIRECTORY, fees=FEES, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_page", side_effect=error or [directory, fees]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        page = (DIRECTORY.encode(), "text/html", cli.URL + "/")
        fetch.side_effect = [page, (FEES.encode(), "text/html", cli.FEES)]
        assert cli.run([])["results"]
        fetch.side_effect = [page, (FEES.encode(), "text/html", cli.URL)]
        assert cli.run([])["error"]["code"] == 6
    directory = DIRECTORY.split('<div class="gp"')[0] + "</div></html>"
    fees = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", FEES, flags=re.S)
    invoke(6, directory=directory)
    invoke(6, fees=fees)
    invoke(6, directory=directory, fees=fees)
    result = invoke(0, ["--search", "mapua", "--enrolment", "limited"])
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["meta"]["fee_source_url"] == cli.FEES
    with patch.object(cli, "run", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert smoke_test.main() == 0
    assert out.getvalue().startswith("[PASS] fixture fee join\n[PASS] live GP directory")
    normal = DIRECTORY.replace("patients limited\">", "patients\">")
    normal_fees = FEES.replace("patients limited", "patients")
    row, = invoke(0, directory=normal, fees=normal_fees)["results"]
    # Notes inside the hidden limited block do not override three visible welcome indicators.
    assert row["enrolment"] == "welcome" and "Example area only" not in str(row)
    phone = '<div class="info--contact info-wrapper"><i class="phone"></i><p>03 555 0000</p></div>'
    with_phone = normal.replace('<div class="info--patients', phone + '<div class="info--patients')
    result = invoke(0, ["--enrolment", "“Wēlcome”"], with_phone, normal_fees)
    assert result["results"][0]["phone"] == "03 555 0000" and not result["meta"]["partial"]
    assert row["phone"] is None
    # A missing closing tag must not turn a contact number into an address.
    invoke(6, directory=with_phone.replace("Māpua</p>", "Māpua"), fees=normal_fees)
    # A valid inline location icon should not prevent the original address lookup.
    styled_address = normal.replace('<i class="fa-solid fa-location-dot"></i>', '<span class="icon"></span>')
    assert invoke(0, directory=styled_address, fees=normal_fees)["results"][0]["address"] == "Example Road, Māpua"
    invoke(6, directory=normal.replace("Welcome</p>", "Welcome</p><p>Existing families only</p>"),
           fees=normal_fees)
    invoke(6, directory=normal, fees=normal_fees.replace("fa-user-check", "fa-users-slash"))
    invoke(6, fees=FEES.replace("</html>", '<a rel="nofollow next" href="?page=2">More</a></html>'))
    card = DIRECTORY[DIRECTORY.index('<div class="gp"'):DIRECTORY.index('</div></div></html>') + 6]
    pair = DIRECTORY.replace(card, card + card.replace("Example GP", "Second GP").replace("/example", "/second"))
    both = re.sub(r"<tbody>(.*?)</tbody>", lambda m: "<tbody>" + m[1] + m[1].replace("Example GP", "Second GP")
                  + "</tbody>", FEES, flags=re.S)
    for directory_page, fee_page in (
        (pair.replace("patients limited", "patients odd", 1), both),
        (pair.replace("Example Road, Māpua", "", 1), both),
        (pair, both.replace("$15.00", "", 1)),
        (pair, both.replace("$15.00", "<s>$15.00</s>", 1)),
        (pair, re.sub(r"<tbody><tr>.*?</tr>", "<tbody>", both, count=1, flags=re.S)),
    ):
        result = invoke(0, directory=directory_page, fees=fee_page)
        assert [r["practice"] for r in result["results"]] == ["Second GP"]
        meta = result["meta"]
        assert meta["listed"] == 2 and meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"][0].startswith("Example GP:")
        assert invoke(6, ["--search", "Example GP"], directory_page, fee_page)["meta"]["partial"]
    assert invoke(0, fees=normal_fees)["results"][0]["enrolment"] == "unknown"
    note = '<p class="limited-patients limited-patients--text">Example area only</p>'
    styled = DIRECTORY.replace("limited-patients--text", "limited-patients--text emphasis")
    assert invoke(0, directory=styled)["results"][0]["restriction"] == "Example area only"
    for extra in ('<span>Extra restriction</span>', '<p>More conditions</p>', '<div>New condition</div>'):
        invoke(6, directory=DIRECTORY.replace(note, note + extra))
    invoke(6, directory=DIRECTORY.replace(note, '<p class="other">Example area only</p>'))
    absent = invoke(0, directory=DIRECTORY.replace(note, ""))["results"][0]
    assert absent["restriction"] is None and absent["enrolment"] == "limited"
    normal = normal.replace(note, "")
    assert invoke(0, directory=normal, fees=normal_fees)["results"][0]["enrolment"] == "welcome"
    closed = normal.replace('new-patients">New Patients Welcome', 'no-patients">Not Currently Enrolling')
    assert invoke(0, directory=closed, fees=normal_fees.replace("patients-welcome", "No New"))["results"][0]["enrolment"] == "closed"
    for old, new in (("</html>", ""), ("$15.00", ""), ("Example GP", "New GP"),
                     ("65+", "66+"), ("Non-", ""), ("</tr>", "")):
        invoke(6, fees=FEES.replace(old, new))
    invoke(6, directory="")
    invoke(6, directory=DIRECTORY.replace('example" class="learn-more"', 'another" class="learn-more"'))
    second = '<a href="/services/find-a-gp/another"><h3>Another GP</h3></a>'
    invoke(6, directory=DIRECTORY.replace("</h3></a>", "</h3></a>" + second))
    invoke(6, directory=DIRECTORY.replace("patients limited\">", "patients wait\">"))
    invoke(6, directory=DIRECTORY.replace("</html>", 'rel="next"</html>'))
    for args in (["--page", "2"], ["--search", " "], ["--search", "unlisted"], ["--enrolment", "other"]):
        invoke(2, args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
