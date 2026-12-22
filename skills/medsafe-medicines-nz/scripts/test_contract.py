#!/usr/bin/env python3
"""Deterministic contract and parser tests for medsafe-medicines-nz."""
from __future__ import annotations

import io
import json
import re
import sys
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(SKILL_DIR.parents[1] / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402

PRODUCTS, LEAFLETS, DETAIL, NOT_FOUND = (
    (FIXTURES / name).read_text(encoding="utf-8")
    for name in ("product-search.html", "leaflet-search.html", "product-detail.html", "product-not-found.html")
)
PRODUCT_FIELDS = {
    "product_id", "trade_name", "form_and_strength", "active_ingredients", "sponsor", "status", "classification",
    "approval_date", "status_notification_date", "previous_names", "source_url", "matched_on",
}


def _empty(page: str) -> str:
    return re.sub(r"\d+ records", "0 records", re.sub(r"<tbody>.*</tbody>", "<tbody></tbody>", page, flags=re.S))


def fake_site(url: str, **_kwargs: object) -> str:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query)
    if parsed.path.endswith("ProductDetail"):
        return DETAIL if query["Product_id"] == ["7502"] else NOT_FOUND
    if parsed.path.endswith("InfoSearch"):
        return LEAFLETS if query["med"][0].casefold() in {"olanzapine", "zypine"} else _empty(LEAFLETS)
    return PRODUCTS if query.get("ingr", [""])[0].casefold() == "olanzapine" else _empty(PRODUCTS)


def run(*argv: str, site: object = fake_site) -> tuple[int, dict]:
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=site), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] and payload["meta"]["publisher"] and payload["meta"]["retrieved_at"].endswith("Z")
    assert "commercial use needs Medsafe's written permission" in payload["meta"]["licence"]
    assert ("error" in payload) is bool(code) and (not code or payload["error"]["code"] == code)
    return code, payload


def test_search_reports_status_and_metadata_only() -> None:
    code, payload = run("search", "olanzapine")
    assert code == 0 and len(payload["results"]) == 5
    zypine = next(row for row in payload["results"] if row["product_id"] == "13526")
    assert set(zypine) == PRODUCT_FIELDS
    assert (zypine["trade_name"], zypine["form_and_strength"]) == ("Zypine", "Film coated tablet 10 mg"), zypine
    assert zypine["classification"] == "Prescription" and zypine["status"] == "Consent given"
    assert zypine["approval_date"] == "2009-07-30" and zypine["previous_names"] == ["Olanzine"]
    assert zypine["matched_on"] == ["active ingredient"]
    assert payload["results"][-1]["status"] == "Approval lapsed", "current approvals must come first"
    assert payload["meta"]["coverage"]["status_counts"] == {"Consent given": 3, "Approval lapsed": 2}
    assert "not medical advice" in payload["meta"]["notes"][0]
    _, payload = run("search", "olanzapine", "--limit", "1")
    assert payload["meta"]["coverage"]["complete"] is False and "Showing 1 of 5" in " ".join(payload["meta"]["notes"])


def test_leaflets_return_links() -> None:
    code, payload = run("leaflets", "zypine", "--type", "cmi")
    assert code == 0 and len(payload["results"]) == 2 and payload["meta"]["coverage"]["source_total"] == 4
    first = payload["results"][0]
    assert first["url"] == "https://www.medsafe.govt.nz/consumers/CMI/z/zypinetab.pdf", first
    assert first["name"] == "Zypine Film coated tablet" and first["status"] == "Approved"


def test_leaflet_paging_is_followed_by_sponsor_or_reported() -> None:
    page = LEAFLETS.replace("4 records", "5 records")
    _, payload = run("leaflets", "zypine", site=lambda url, **kw: page if "InfoSearch" in url else fake_site(url))
    assert payload["meta"]["coverage"]["complete"] is False
    assert any(note.startswith("PARTIAL: read 4 of the 5") for note in payload["meta"]["notes"])
    other = LEAFLETS.replace("Zypine", "Another").replace("zypine", "another")

    def by_sponsor(url: str, **kwargs: object) -> str:
        if "InfoSearch" not in url:
            return fake_site(url)
        return other if "spon=" in url else LEAFLETS.replace("4 records", "8 records")

    _, payload = run("leaflets", "zypine", site=by_sponsor)
    assert payload["meta"]["coverage"]["read"] == 8 and payload["meta"]["coverage"]["complete"] is True


def test_product_detail_excludes_clinical_text() -> None:
    code, payload = run("product", "7502")
    record = payload["results"][0]
    assert code == 0 and record["status"] == "Consent given" and record["sponsor"] == "Pharmaco (NZ) Ltd"
    assert record["application_date"] == "1995-10-11" and record["approval_date"] == "1997-07-03", record
    assert record["active_ingredients"] == ["Olanzapine 5mg"]
    assert record["consumer_leaflet_url"].endswith("/consumers/CMI/z/Zyprexa.pdf")
    assert "/profs/datasheet/" in record["data_sheet_url"]
    text = json.dumps(payload)
    assert "FIXTURE-INDICATION-TEXT" in DETAIL and "FIXTURE-INDICATION-TEXT" not in text
    assert "P O Box" in DETAIL and "P O Box" not in text


def test_empty_is_not_a_verdict() -> None:
    code, payload = run("search", "zzqq")
    assert code == 0 and payload["results"] == [] and payload["meta"]["coverage"]["complete"] is False
    assert "not proof the medicine is unapproved" in " ".join(payload["meta"]["notes"])
    _, payload = run("leaflets", "zzqq")
    assert "says nothing about whether the medicine is approved" in " ".join(payload["meta"]["notes"])


def test_bad_input_and_failures() -> None:
    for argv in (["search", "x"], ["search", "olanzapine", "--status", "fine"], ["product", "abc"], ["product", "1"], ["search", "olanzapine", "--limit", "0"], ["nope"]):
        assert run(*argv)[0] == 2, argv
    broken = {
        "count": PRODUCTS.replace("5 records", "6 records"), "column": PRODUCTS.replace("Sponsor", "Company"),
        "form only": "<form></form>", "date": PRODUCTS.replace("30/07/2009", "July 2009"),
    }
    for label, page in broken.items():
        assert run("search", "olanzapine", site=lambda url, _page=page, **kw: _page)[0] == 6, label
    assert run("product", "7502", site=lambda url, **kw: DETAIL.replace("Regulatory status", "State"))[0] == 6
    for error, expected in ((cli.nzfetch.RateLimited("slow", retry_after="60"), 4), (cli.nzfetch.Blocked("no"), 4), (cli.nzfetch.FetchError("down"), 5)):
        code, payload = run("search", "olanzapine", site=error)
        assert code == expected and payload["results"] == []
    assert run("search", "olanzapine", site=cli.nzfetch.RateLimited("slow", retry_after="60"))[1]["error"]["retry_after"] == "60"


def test_links_stay_on_medsafe() -> None:
    page = LEAFLETS.replace('href="/consumers/CMI/z/zypinetab.pdf"', 'href="https://example.invalid/x.pdf"')
    _, payload = run("leaflets", "zypine", site=lambda url, **kw: page)
    assert payload["results"][0]["url"] is None and "no usable PDF link" in " ".join(payload["meta"]["notes"])


def main() -> int:
    result = audit_skill(SKILL_DIR)
    if result["ok"]:
        for name, test in list(globals().items()):
            if name.startswith("test_") and callable(test):
                test()
                result["checks"].append(name)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
