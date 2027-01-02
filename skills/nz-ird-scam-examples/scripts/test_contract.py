#!/usr/bin/env python3
"""Offline parser and CLI contract for nz-ird-scam-examples."""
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
SCAMS = (ROOT / "tests/fixtures/latest-scams.html").read_text(encoding="utf-8")
NUMBERS = (ROOT / "tests/fixtures/when-we-phone-you.html").read_text(encoding="utf-8")


def call(*args, page=None, failure=None, today=(2026, 12, 30)):
    page = page if page is not None else NUMBERS if args[:1] == ("numbers",) else SCAMS
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), redirect_stderr(err), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(*today, tzinfo=cli.NZ)
        return cli.main(list(args)), out.getvalue(), err.getvalue()


def ask(*args, expected=0, **kw):
    code, out, _ = call(*args, "--json", **kw)
    data = json.loads(out)
    assert code == expected, data
    assert data["meta"]["source_url"].startswith("https://www.ird.govt.nz/") and data["meta"]["retrieved_at"].endswith("Z")
    assert "status" not in data
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_numbers():
    data = ask("numbers")
    meta, rows = data["meta"], data["results"]
    assert meta["published"] == meta["returned"] == len(rows) == 19 and not meta["partial"]
    assert meta["latest_data"] == "2026-05-27" and "warnings" not in meta
    assert [(r["number"], r["purpose"]) for r in rows if r["type"] == "text"] == [
        ("5678", "most messages"), ("4478", "Inland Revenue recruitment team only")]
    phones = {r["number"]: r["purpose"] for r in rows if r["type"] == "phone"}
    # Two separate lists, a dash without a space before it, and a purpose that itself holds a dash.
    assert len(phones) == 17 and phones["0800 221 221"] == "Child support"
    assert phones["+64 4 832 5200"] == "Employers" and phones["+64 4 832 5231"] == "Micro-business"
    assert meta["ird_says"]["text"] == "All our text messages will come from 1 of these numbers."
    assert len(ask("numbers", "--type", "text")["results"]) == 2

    for spelling in ("+64 4 832 5242", "048325242", "(04) 832-5242", "0064 4 832 5242", "64 4 8325242", "+64 (0)4 832 5242"):
        found = ask("numbers", "--number", spelling)
        assert found["meta"]["listed"] is True and found["results"][0]["purpose"] == "Student loans", spelling
    assert ask("numbers", "--number", "+64 800 227 773")["results"][0]["purpose"] == "Working for Families"
    for other in ("021 555 0100", "+61 4 832 5242", "5679"):
        found = ask("numbers", "--number", other)
        assert found["results"] == [] and found["meta"]["listed"] is False and found["meta"]["published"] == 19
    assert "is not on this IRD page" in call("numbers", "--number", "5679")[1]
    # A phone number without its area code could be wrongly reported as not listed.
    for bad in ("832 5242", "IRD", "", "12", "5678 or 4478", "+", "x" * 5):
        ask("numbers", "--number", bad, expected=2)
    ask("numbers", "--number", "5678", "--type", "text", expected=2)
    ask("numbers", "--type", "fax", expected=2)

    odd = NUMBERS.replace("4478 (Inland Revenue recruitment team only)", "Our recruitment team")
    data = ask("numbers", page=odd)
    assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Our recruitment team"] and len(data["results"]) == 18
    unsure = ask("numbers", "--number", "4478", page=odd)
    assert "listed" not in unsure["meta"] and unsure["meta"]["warnings"]
    assert ask("numbers", page=NUMBERS.replace("5678 (most messages)", "5678"))["results"][0]["purpose"] is None
    for page in ("", NUMBERS[:-60], NUMBERS.replace("Text (SMS) messages", "Other"),
                 NUMBERS.replace("27 May 2026", "soon"), NUMBERS.replace('id="main-content"', "")):
        ask("numbers", page=page, expected=6)


def check_examples():
    data = ask("examples")
    rows = data["results"]
    assert data["meta"]["published"] == len(rows) == 5
    assert [r["channel"] for r in rows] == ["email", "email", "email", "text", "website"]
    assert rows[0]["title"] == "Your tax summary is available - tax refund email scam" and len(rows[0]["signs"]) == 5
    assert rows[3]["signs"][2] == "we do not send messages from a 'MyIR Team' (3)."
    assert len(rows[4]["description"]) == 4 and not rows[4]["signs"]
    general = data["meta"]["ird_says"]["Text (SMS) scams"]
    assert general["intro"] == "We will not send you:" and general["points"][1] == "links in text messages."
    assert data["meta"]["ird_says"]["Other scams"]["intro"] == "Scammers may also use fake:"
    assert "cdn-cgi" not in json.dumps(data) and ".ashx" not in json.dumps(data)
    assert len(ask("examples", "--channel", "email", "--search", "BANK details")["results"]) == 1
    family = SCAMS.replace("Missing bank details", "Whānau bank details")
    assert len(ask("examples", "--search", "whanau", page=family)["results"]) == 1
    # Nothing matches: a successful empty answer that still says how many were read.
    for args in (("--channel", "phone"), ("--search", "cryptocurrency")):
        none = ask("examples", *args)
        assert none["results"] == [] and none["meta"]["published"] == 5 and not none["meta"]["partial"]
    ask("examples", "--channel", "fax", expected=2)
    ask("examples", "--search", " ", expected=2)

    shown = ask("examples", page=SCAMS.replace(
        "this is not our address (1)", "it came from help@refund.example and links to http://refund.example/pay or tax-refund.example", 1))
    signs = shown["results"][0]["signs"][0]
    assert "example" not in signs and signs.count("[address removed]") == 3
    odd = ask("examples", page=SCAMS.replace("Missing bank details - tax refund email scam", ""))
    assert len(odd["results"]) == 4 and odd["meta"]["partial"] and odd["meta"]["published"] == 5
    assert ask("examples", today=(2028, 1, 1))["meta"]["warnings"]
    ask("examples", page=SCAMS.replace("component vignette", "component other"), expected=6)
    ask("examples", page=SCAMS[: len(SCAMS) // 2], expected=6)


def check_failures():
    net = cli.nzfetch
    for command in ("numbers", "examples"):
        ask(command, failure=net.Blocked("challenge"), expected=4)
        ask(command, failure=net.FetchError("timed out"), expected=5)
        ask(command, failure=net.UnexpectedReply("HTTP 404"), expected=6)
        ask(command, failure=net.WrongPage("redirected"), expected=6)
        assert ask(command, failure=net.RateLimited("HTTP 429", retry_after="60"), expected=4)["error"]["retry_after"] == "60"
        code, out, err = call(command, failure=net.Blocked("challenge"))
        assert code == 4 and not out and "blocked" in err
    ask(expected=2)


def check_fixture():
    check_numbers()
    check_examples()
    check_failures()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
