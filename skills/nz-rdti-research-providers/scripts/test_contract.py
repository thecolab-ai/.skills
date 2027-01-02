#!/usr/bin/env python3
"""Offline parser and CLI contract for nz-rdti-research-providers."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROVIDERS = (ROOT / "tests/fixtures/providers.html").read_text(encoding="utf-8")
CERTIFIERS = (ROOT / "tests/fixtures/certifiers.html").read_text(encoding="utf-8")


def call(*args, page=None, failure=None, fewest=10):
    page = page if page is not None else CERTIFIERS if args[:1] == ("certifiers",) else PROVIDERS
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), redirect_stderr(err), \
            patch.object(cli, "FEWEST_PROVIDERS", fewest), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 30, tzinfo=cli.NZ)
        return cli.main(list(args)), out.getvalue(), err.getvalue()


def ask(*args, expected=0, **kw):
    code, out, _ = call(*args, "--json", **kw)
    data = json.loads(out)
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def names(data):
    return [row["name"] for row in data["results"]]


def check_providers():
    data = ask("providers")
    rows = {row["name"]: row for row in data["results"]}
    # 20 headings, one of them an empty leftover on IRD's page.
    assert data["meta"]["published"] == len(rows) == 19 and not data["meta"]["partial"] and "warnings" not in data["meta"]
    assert data["meta"]["latest_data"] == "2026-11-13"
    assert all(row["research_area"] for row in rows.values())
    areas = {
        "Abacus Bio Limited": "Broad research capability",
        "Edison Darby Limited": "Image processing",  # "Main research area: "
        "Gemnetics ABL Limited": "Broad range of expertise",  # en dash
        "Peerage Products Limited": "Cosmetics, skin care and toiletries",  # "Main research - "
        "Propellerhead Limited": "Information and computing services",  # no label
        "C A Afford Limited": "Chemical engineering",  # email link in the same paragraph
        "Process Co Engineering and Safety Limited": "Process engineering",
        "Invetus NZ Limited": "Product design – hardware, software and AI",
    }
    for name, area in areas.items():
        assert rows[name]["research_area"] == area, rows[name]
    # An editor link, an email inside an address and a broken email link are all left out.
    for name, sites in json.loads((ROOT / "tests/fixtures/expected-websites.json").read_text(encoding="utf-8")).items():
        assert rows[name]["websites"] == sites, rows[name]
    assert "@" not in json.dumps(data) and "email" not in json.dumps(data) and "cdn-cgi" not in json.dumps(data)

    found = ask("providers", "--area", "AI")
    assert names(found) == ["AcesForge Limited", "Deep Knowledge Limited", "Invetus NZ Limited"]
    assert found["meta"]["area_terms"] == ["ai", "artificial intelligence"]
    assert "University of Canterbury" in found["meta"]["broad_providers_not_matched"]
    assert names(ask("providers", "--area", "software", "--area", "chemical engineering")) == [
        "AcesForge Limited", "C A Afford Limited", "Invetus NZ Limited"]
    assert "Abacus Bio Limited" in names(ask("providers", "--area", "broad"))
    none = ask("providers", "--area", "volcanoes")
    assert none["results"] == [] and none["meta"]["published"] == 19 and none["meta"]["broad_providers_not_matched"]
    assert names(ask("providers", "--name", "aces forge")) == ["AcesForge Limited"]
    assert names(ask("providers", "--name", "Pacific Flavours and Ingredients Ltd")) == ["Pacific Flavours & Ingredients Limited"]
    # The everyday name is not the listed one. A bare "nothing matches" would be wrong.
    for asked, name in (("Canterbury University", "University of Canterbury"),
                        ("Pacific Flavours Ingredients", "Pacific Flavours & Ingredients Limited"),
                        ("AcesForge New Zealand", "AcesForge Limited")):
        found = ask("providers", "--name", asked)
        assert names(found) == [name] and "any order" in found["meta"]["warnings"][0], asked
    near = ask("providers", "--name", "Cawthorn Institute")
    assert near["results"] == [] and near["meta"]["similar_names"] == ["Cawthron Institute Trust Board"]
    assert "similar_names" not in ask("providers", "--name", "Example Nobody")["meta"]

    page = ask("providers", "--limit", "10")
    assert page["meta"]["next_offset"] == 10 and page["meta"]["matched"] == 19
    rest = ask("providers", "--limit", "10", "--offset", "10")
    assert names(page) + names(rest) == list(rows) and "next_offset" not in rest["meta"]
    for bad in (("--offset", "19"), ("--limit", "0"), ("--area", "-"), ("--name", "x"), ("--region", "Otago")):
        ask("providers", *bad, expected=2)

    blank = ask("providers", "--area", "image", page=PROVIDERS.replace("Main research area - Process engineering", ""))
    assert blank["meta"]["no_area_listed"] == ["Process Co Engineering and Safety Limited"] and blank["meta"]["warnings"]
    nameless = ask("providers", page=PROVIDERS.replace("<h3>Edison Darby Limited</h3>", "<h3> </h3>"))
    assert nameless["meta"]["partial"] and len(nameless["results"]) == 18 and nameless["meta"]["published"] == 19
    contact = ask("providers", page=PROVIDERS.replace("Image processing", "Image processing, person@example.invalid 021 555 0100"))
    assert "example" not in json.dumps(contact) and "0100" not in json.dumps(contact)
    ask("providers", fewest=50, expected=6)
    for page in ("", PROVIDERS[: len(PROVIDERS) // 2], PROVIDERS.replace("accordion-content", "panel"),
                 PROVIDERS.replace("13 Nov 2026", "today"), PROVIDERS.replace('id="main-content"', "")):
        ask("providers", page=page, expected=6)


def check_certifiers():
    data = ask("certifiers")
    rows = {row["name"]: row for row in data["results"]}
    assert len(rows) == data["meta"]["published"] == 11 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"] == "2025-01-06" and "days ago" in data["meta"]["warnings"][0]
    assert [row["certifier_status"] for row in rows.values()].count("Approved") == 9
    # The page's hidden machine date for this one is wrong (18 November 2020). The date shown is used.
    hamilton = rows["PKF Hamilton Audit Limited"]
    assert (hamilton["certifier_status"], hamilton["approved_on"], hamilton["ceased_on"]) == ("Ceased", "2021-03-08", "2022-02-02")
    assert rows["RSM Hayes Audit"]["approved_on"] == "2021-08-16" and rows["Deloitte Limited"]["approved_on"] == "2021-08-09"
    assert rows["Deloitte Limited"]["trade_name"] == "Deloitte Limited"
    assert len(ask("certifiers", "--status", "ceased")["results"]) == 2
    assert names(ask("certifiers", "--name", "PwC")) == ["PricewaterhouseCoopers"]
    # IRD misspells one name and lists EY in full. Both are still found, and said to be found another way.
    for asked, name in (("Grant Thornton", "Grant Thorton New Zealand Limited"), ("EY", "Ernst & Young Limited"),
                        ("EY New Zealand", "Ernst & Young Limited")):
        found = ask("certifiers", "--name", asked)
        assert names(found) == [name] and "web address" in found["meta"]["warnings"][0]
    assert names(ask("certifiers", "--name", "Ernst Young")) == ["Ernst & Young Limited"]
    none = ask("certifiers", "--name", "Example Audit Firm")
    assert none["results"] == [] and none["meta"]["matched"] == 0
    assert "Nothing on IRD's list" in call("certifiers", "--name", "Example Firm")[1]
    ask("certifiers", "--status", "pending", expected=2)

    odd = ask("certifiers", page=CERTIFIERS.replace("9 August 2021", "winter 2021"))
    assert len(odd["results"]) == 10 and odd["meta"]["partial"] and "Deloitte Limited" in odd["meta"]["skipped"][0]
    fresh = CERTIFIERS.replace("<strong>Status</strong>: Approved", "<strong>Status</strong>: Suspended")
    assert {row["certifier_status"] for row in ask("certifiers", page=fresh)["results"]} == {"Approved", "Ceased", "Suspended"}
    some = ask("certifiers", "--status", "approved", page=fresh)
    assert len(some["results"]) == 8 and some["meta"]["partial"] and "Suspended" in some["meta"]["warnings"][0]
    ask("certifiers", page=CERTIFIERS.replace("Status", "State"), expected=6)


def check_failures():
    net = cli.nzfetch
    for command in ("providers", "certifiers"):
        ask(command, failure=net.Blocked("challenge"), expected=4)
        ask(command, failure=net.FetchError("timed out"), expected=5)
        ask(command, failure=net.UnexpectedReply("HTTP 404"), expected=6)
        ask(command, failure=net.WrongPage("redirected"), expected=6)
        assert ask(command, failure=net.RateLimited("HTTP 429", retry_after="60"), expected=4)["error"]["retry_after"] == "60"
        code, out, err = call(command, failure=net.Blocked("challenge"))
        assert code == 4 and not out and "blocked" in err
    ask(expected=2)


def check_fixture():
    check_providers()
    check_certifiers()
    check_failures()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
