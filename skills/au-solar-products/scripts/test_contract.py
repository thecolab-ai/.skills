#!/usr/bin/env python3
"""Offline CER product and command tests."""
import io
import json
from contextlib import redirect_stdout
import re
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "tests/fixtures"


def run(code, kind="battery", model="BW-BAT", offset=0, *, error=None, change=None, page_change=None,
        redirect=None, exact=False, literal=False, human=False):
    slug = cli.TYPES.get(kind, "solar-batteries")
    page = (FILES / (slug + ".html")).read_text()
    raw = (FILES / (slug + ".csv")).read_bytes()
    if change:
        raw = change(raw)
    page = re.sub(r"[0-9.]+ KB CSV", f"{len(raw) / 1024:.2f} KB CSV", page)
    if page_change:
        page = page_change(page)
    url = f"https://cer.gov.au/document/cec-approved-{slug}-0"
    out = io.StringIO()
    with patch.object(cli, "today", return_value=date(2026, 12, 23)), redirect_stdout(out), \
            patch.object(cli, "fetch_text", return_value=page, side_effect=error), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/csv", redirect or url)) as fetch:
        args = [kind, model, "--offset", str(offset)]
        if exact:
            args.append("--exact")
        if literal:
            args.append("--literal")
        actual = cli.main(args if human else [*args, "--json"])
    assert actual == code, out.getvalue()
    if human:
        return out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert payload["meta"]["source_url"] == url == fetch.call_args.args[0]
        assert payload["meta"]["latest_data"] == ("2026-06-01" if page_change else "2026-12-21") and payload["meta"]["file_rows"] == len(raw.splitlines()) - 1
        assert payload["meta"]["suspension_information"] == cli.SOURCE_URL
    return payload


def fixtures():
    with patch.object(cli, "SIZE", 1):
        first = run(0)
        assert first["meta"]["total"] == 2 and first["meta"]["next_offset"] == 1
        assert first["results"][0]["Nominal Battery Capacity (kWh)"] == "9.6"
        last = run(0, offset=1)
        assert last["meta"]["paging_finished"] and last["meta"]["partial"]
        assert last["results"][0]["CEC Expiry Date"] == "15/09/2026"
    panel = run(0, "panel", "FULLBLACK-01")["results"][0]
    assert panel["Expiry Date"] == "31/03/2025" and panel["Fire Tested"] == "Yes"
    assert run(0, "inverter", "force 10.5s")["results"][0]["AC Power (kW)"] == "10.5"
    run(6, redirect="https://cer.gov.au/document/cec-approved-inverters-0")
    run(0, redirect="https://cer.gov.au/document/cec-approved-solar-batteries-0/")
    run(2, "other")
    run(2, model=" ")
    run(2, model="missing")
    run(2, offset=2)
    assert "45 days old" in run(0, page_change=lambda p: p.replace("21 December", "1 June"))["meta"]["warning"]
    for old, new in (("KB CSV", "KB ZIP"), ("21 December", "31 December"),
                     ("Last updated", "Other"), ("( 0.", "( 2.")):
        run(6, page_change=lambda p: p.replace(old, new))
    for bad in (lambda r: b"", lambda r: r[:-2], lambda r: r.replace(b"Model Number", b"Model"),
                lambda r: r.replace(b"9.6,9.6", b"nan,9.6").replace(b"15.36,15.36", b"nan,15.36")):
        run(6, change=bad)
    assert run(0, model="BW‑BĀT–9.6P", exact=True)["meta"]["total"] == 2
    run(2, model="BW-BAT", exact=True)
    run(2, model=" ’ ")
    assert run(0, "panel", "“FullBlāck–DG–01–445”")["results"][0]["Model Number"].endswith("(IEC 61215-2021)")
    assert run(0, "inverter", "Force   10.0S")["results"][0]["AC Power (kW)"] == "10"
    assert run(0, model="Battery Box Premium")["results"][0]["Brand Name"] == "BYD"
    assert run(0, model="battery-box", literal=True)["meta"]["total"] == 1
    run(2, model="Battery Box", literal=True)
    assert run(0, model="BAT-")["meta"]["total"] == 2  # Exclude Battery-Box.
    assert run(0, model="-")["meta"]["total"] == 3
    run(2, model="BW-BAT-9.6P-", exact=True)
    for change in (lambda r: r + r.splitlines(keepends=True)[1],
                   lambda r: r.replace(b",9.6,", b",nan,", 1),
                   lambda r: r.replace(b"31/12/2027", b"31/12/2024", 1),
                   lambda r: r.replace(b",NEOVOLT,", b",,", 1)):
        part = run(0, change=change)
        assert part["meta"]["partial"] and part["meta"]["skipped"] == 1
        assert part["meta"]["skipped_rows"][0]["name"] == "BW-BAT-9.6P"
        assert part["results"][-1]["CEC Expiry Date"] == "15/09/2026"
    def bad_panel(raw):
        return raw.replace(b"Yes", b"?", 1)

    text = run(0, "panel", "FullBlack", change=bad_panel, human=True)
    assert "Skipped record 1 | 1KOMMA5°-Fullblack-01-425" in text and "DG-01-445" in text
    assert run(0, "panel", "FullBlack", change=bad_panel)["meta"]["returned"] == 2
    run(6, "panel", "01-425", change=bad_panel)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


def check_empty():
    slug = cli.TYPES["battery"]
    empty = (FILES / (slug + ".csv")).read_bytes().splitlines(keepends=True)[0]
    page = (FILES / (slug + ".html")).read_text()
    page = re.sub(r"[0-9.]+ KB CSV", f"{len(empty) / 1024:.2f} KB CSV", page)
    url = f"https://cer.gov.au/document/cec-approved-{slug}-0"
    for flags in (["--json"], []):
        args = ["battery", "BW-BAT"] + flags
        with patch.object(cli, "fetch_text", return_value=page), patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "text/csv", url)), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    run(6, change=lambda raw: raw.splitlines(keepends=True)[0], page_change=lambda p: p.replace("( 0.", "( 2."))


def check_redirects():
    url = "https://cer.gov.au/document_page/cec-approved-inverters"
    final = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", final)):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", "https://cer.gov.au/")):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Lost CER resource")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture products, approval periods, local pages and failures")
