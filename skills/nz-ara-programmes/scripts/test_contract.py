#!/usr/bin/env python3
"""Check Ara catalogue selection and partial programme responses offline."""
from datetime import datetime
import json
import re
from unittest.mock import patch

import cli
from smoke_test import ROOT, INDEX, PAGE, fixture
from contract_test import audit_skill

ARGS = ["--programme", "nz2612-CIVL"]


def check(code=0, args=ARGS, page=PAGE, index=INDEX):
    with patch.object(cli, "fetch", side_effect=[index, page]):
        data = cli.run([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert not data["results"]
    return data


def tests():
    fixture()
    assert check(args=["--search", "CIVIL engineering"])["meta"]["returned"] == 1
    assert check(args=[])["meta"]["returned"] == 2
    for args in (["--programme", "nz2612"], ["--search", "unknown"], ["--page", "2"],
                 ["--programme", "https://example.org"], ["--search", ""]):
        check(2, args)
    for index in ("", INDEX[:-15], INDEX.replace("www.ara", "elsewhere")):
        check(6, index=index)
    other = re.findall(r"<url>.*?</url>", INDEX)[-1]
    for extra in (other, other.replace("nz2612-test-other", "broken_slug")):
        modified = INDEX.replace("</urlset>", extra + "</urlset>")
        for args in (["--search", "civil"], ARGS):
            data = check(args=args, index=modified)
            assert data["meta"]["partial"] and data["meta"]["skipped_count"] >= 1
            assert data["meta"]["skipped"] and len(data["results"]) == 1
    duplicate = INDEX.replace("</urlset>", other + "</urlset>")
    assert check(args=[], index=duplicate)["meta"]["total"] == 1
    check(6, args=["--programme", "nz2612-test"], index=duplicate)
    for page in ("", PAGE[:-8], PAGE.replace("</html>", '<link rel="next"></html>'),
                 PAGE.replace("NZ2612-CIVL", "XX"), PAGE.replace("Information", "Other")):
        check(6, page=page)
    block, = re.findall(r'<section class="keyDetailsBlock.*?</section>', PAGE, re.S)
    assert check(page=PAGE.replace(block, block*2))["meta"]["fee_blocks"] == 1
    for wrapper in ('<div class="d-flex mb-1" data-row="fee">', '<div class="fee-row">'):
        changed = PAGE.replace('<div class="d-flex mb-1">', wrapper)
        assert check(page=changed)["results"][0]["fees"] == check()["results"][0]["fees"]
    for tag in ("<h4", '<section class="keyDetailsBlock bg-white"'):
        hidden = check(page=PAGE.replace(tag, tag + " hidden"))
        assert hidden["meta"]["partial"] and not hidden["results"][0]["fees"]
    missing_label = check(page=PAGE.replace("label font-weight-bold", "other", 1))["results"][0]
    assert missing_label["skipped"] == ["2027 fee block 1 row 1"]
    assert missing_label["fees"][0]["fields"] == {"Valid To": "December 31, 2027"}
    hidden_row = check(page=PAGE.replace('<div class="d-flex', '<div hidden class="d-flex', 1))
    assert hidden_row["meta"]["partial"] and "Domestic Fee" not in hidden_row["results"][0]["fees"][0]["fields"]
    conflict = check(page=PAGE.replace(block, block+block.replace("7,808", "8,000")))
    assert conflict["meta"]["partial"] and conflict["meta"]["fee_blocks"] == 2
    for wrapper in ("<del>{}</del>", "<s>{}</s>", "<span hidden>{}</span>",
                    '<span style="display: none">{}</span>', '<span style="text-decoration:line-through">{}</span>'):
        withdrawn = PAGE
        for value in ("$7,808 - $8,400 per year", "Advised before enrolment", "15 February 2027"):
            withdrawn = withdrawn.replace(value, wrapper.format(value))
        data = check(page=withdrawn)
        row = data["results"][0]
        assert row["fees"][0]["fields"]["Domestic Fee"] is None and data["meta"]["partial"]
        assert row["fees"][0]["fields"]["Valid To"] == "December 31, 2027"
        assert row["additional_equipment_fees"] is None
        assert [card["start_date"] for card in row["intakes"]] == ["2027-07-19"]
    for old, new in (("data-tag=", "data-unknown="), ("Start date:", "Unknown:"),
                     ("text text-left", "price"), (block, ""), ("2027", "2020")):
        data = check(page=PAGE.replace(old, new, 1))
        assert data["meta"]["partial"] and data["results"][0]["intakes"][-1]["start_date"] == "2027-07-19"
    info = {"Type": "Diploma", "Code": "NZ2612", "Credits": "240", "Level": "6",
            "Available Part time": "Yes", "Next starts": "February 2027",
            "Application close date": "1 September 2026", "International application close date": "Please enquire"}
    table = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in info.items())
    more = PAGE.replace("</table>", table + "</table>")
    for link in ("‘NZ2612–CĪVL’", check()["results"][0]["url"]):
        assert check(args=["--programme", link], page=more)["results"][0]["information"] == info
    check(2, args=["--programme", cli.PREFIX + "nz2612-civl/"])
    broken = more.replace("text text-left", "price", 1).replace("15 February 2027", "?")
    broken = broken.replace("<td>240</td>", "<td hidden>240</td>")
    data = check(page=broken)
    row = data["results"][0]
    assert data["meta"]["partial"] and row["skipped_count"] == 3
    assert "Credits" not in row["information"]
    assert all(any(name in skip for skip in row["skipped"]) for name in ("Credits", "fee block 1 row 1 Domestic Fee", "Civil"))
    assert row["fees"][0]["fields"] == {"Valid To": "December 31, 2027"}
    none = check(page=PAGE.replace("Start date:", "Unknown:"))
    assert none["results"][0]["skipped_count"] == 2 and none["results"][0]["fees"]
    assert none["meta"]["partial"] and "No intakes listed" not in none["meta"]["notice"]
    check(4, index=cli.nzfetch.Blocked("challenge"))
    limited = check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    check(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    check(6, args=[], index=INDEX.split("</url>", 1)[0] + "</url></urlset>")
    for trimmed in (PAGE.split("</select>")[0] + "</select></section></html>",
                    PAGE.split('<section class="programIntakeListBlock')[0] + "</html>"):
        result = check(page=trimmed)
        assert result["meta"]["partial"] and result["meta"]["issues"]
        assert result["results"][0]["fees"] == check()["results"][0]["fees"]
        assert result["results"][0]["intakes"] == [] and "No intakes listed" not in result["meta"]["notice"]
    check(6, page=PAGE + '<link rel = next href="?page=2">')
    no_intakes = (ROOT / "tests/fixtures/no-intakes.html").read_text()
    joinery = re.search(r'href="([^"]+)"', no_intakes)[1]
    civil = re.search(r'href="([^"]+)"', PAGE)[1]
    index = INDEX.replace(civil, joinery)
    args = ["--programme", "nz2343-cabi"]
    data = check(args=args, index=index, page=no_intakes)
    assert data["results"][0]["intakes"] == [] and "No intakes listed" in data["meta"]["notice"]
    check(6, args=args, index=index, page=no_intakes.replace("Enquire Now", "Maintenance"))
    check(6, page=no_intakes)
    assert cli.same_programme(cli.PREFIX + "certificate-in-digital-media-and-design",
                              cli.PREFIX + "nz2629-dmde-new-zealand-certificate-in-digital-media-and-design-level-4/")
    for final, code in ((civil.rstrip("/"), 0), (joinery, 6), (civil + "?error=1", 6), (cli.PREFIX, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (INDEX.encode(), "", cli.INDEX), (PAGE.encode(), "", final)]):
            assert cli.run(ARGS).get("error", {}).get("code", 0) == code
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(INDEX.encode(), "", cli.PREFIX)):
        assert cli.run([])["error"]["code"] == 6
    from nztime import NZ
    assert cli.NZ is NZ
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        tests()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
