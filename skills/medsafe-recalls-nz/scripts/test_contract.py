#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import io
import json
import sys
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from medsafe_recalls import parse_detail, parse_results  # noqa: E402


def run_parser_tests() -> None:
    nested_detail_html = (
        "<table><tr><td>"
        "<table>"
        "<tr><th>Medsafe Reference</th><td>REF-1</td></tr>"
        "<tr><th>Brand</th><td>Actual Brand</td></tr>"
        "</table>"
        "<table>"
        "<tr><th>Brand</th><td>Unrelated</td></tr>"
        "</table>"
        "</td></tr></table>"
    )
    parsed = parse_detail(nested_detail_html, "https://example.invalid", "test")
    if parsed.get("medsafe_reference") != "REF-1" or parsed.get("brand") != "Actual Brand":
        raise AssertionError(f"sibling nested tables leaked across detail table: {parsed}")

    nested_results_html = (
        "<table><tr><td>"
        "<table>"
        "<tr><th>Date</th><th>Brand Name</th><th>Recall Action</th></tr>"
        '<tr><td>7/7/2026</td><td><a href="RecallDetail.asp?ID=37032">NextPhase Y connectors</a></td><td>Update IFU</td></tr>'
        "</table>"
        "<table>"
        "<tr><td>Footer note</td></tr>"
        "</table>"
        "</td></tr></table>"
    )
    rows = parse_results(nested_results_html, "https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp", "test")
    if len(rows) != 1 or rows[0]["id"] != "37032":
        raise AssertionError(f"nested results table failed isolation: {rows}")


PRODUCT_PAGE = (SKILL_DIR / "tests" / "fixtures" / "product-search-olanzapine.html").read_text(encoding="utf-8")
NO_PRODUCTS = "<p><strong>0 records found</strong></p>" + PRODUCT_PAGE[PRODUCT_PAGE.index("<table"):PRODUCT_PAGE.index("<tbody>")] + "</table>"
RECALL_HEADER = "<table><tr><th>Date</th><th>Brand Name</th><th>Recall Action</th></tr>"


class FakeMedsafe:
    """The live behaviour that hid recalls: name search only, newest first, ingredients in another database."""

    def __init__(self, products: str = PRODUCT_PAGE, product_error: Exception | None = None, heading: str | None = None) -> None:
        self.products, self.product_error, self.heading = products, product_error, heading
        # Thirty newer recalls push the olanzapine brand past the old newest-20 scan.
        self.recalls = [(str(900 + n), f"{1 + n % 28}/11/2026", f"Newer Product {n}") for n in range(30)]
        self.recalls += [("33362", "2/12/2024", "Zypine"), ("33362", "2/12/2024", "Zypine Twin Pack"), ("500", "1/2/2020", "Zypine-Like Cream"), ("501", "1/2/2019", "Zyprexa Something")]

    def __call__(self, url: str, data: bytes | None = None, **_kwargs: object) -> str:
        if "/DbSearch/" in url:
            if self.product_error:
                raise self.product_error
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            return self.products if "olanz" in query.get("ingr", query.get("brand", [""]))[0].casefold() else NO_PRODUCTS
        if "RecallDetail.asp" in url:
            ident = url.rsplit("=", 1)[1]
            name = next((brand for key, _, brand in self.recalls if key == ident), None)
            if name is None:
                return "<p>Nothing here</p>"
            return f"<table><tr><td>Medsafe Reference:</td><td>{ident}</td></tr><tr><td>Brand Name:</td><td>{name}</td></tr></table>"
        term = urllib.parse.parse_qs((data or b"").decode()).get("txtName", [""])[0]
        rows = "".join(
            f'<tr><td>{date}</td><td><a href="RecallDetail.asp?ID={key}">{brand}</a></td><td>Recall</td></tr>'
            for key, date, brand in self.recalls if term.casefold() in brand.casefold()
        )
        heading = f"<h3 id=\"results\">Medicine recall action search for products like {self.heading or term}.</h3>"
        return heading + (RECALL_HEADER + rows + "</table>" if rows else "Nothing was found matching your search criteria")


def run_cli(site: FakeMedsafe, *argv: str) -> tuple[int, dict, str]:
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=site), \
            mock.patch.object(sys, "argv", ["cli.py", *argv]), redirect_stdout(out), redirect_stderr(err):
        code = cli.main()
    text = out.getvalue()
    return code, json.loads(text) if "--json" in argv and text else {"text": text}, err.getvalue()


def test_ingredient_finds_recalls_of_its_brands() -> None:
    """Regression: 'olanzapine' found nothing although its brand Zypine had been recalled."""
    code, result, err = run_cli(FakeMedsafe(), "medicine", "olanzapine", "--json")
    assert code == 0, err
    assert result["data"], "the recall of an olanzapine brand was reported as not found"
    assert {row["id"] for row in result["data"]} == {"33362", "500"}, result["data"]
    first = result["data"][0]
    assert first["matched_on"] == {"basis": "same_name", "brand": "Zypine", "active_ingredients": "Olanzapine"}, first
    coverage = result["query"]["coverage"]
    assert {"Zypine", "Olanzine", "Olanzaccord"} <= set(coverage["ingredient_lookup"]["brands_checked"])
    assert coverage["ingredient_lookup"]["recalls_compared"] == 34 and coverage["newest_recall_listed"] == "28/11/2026"
    assert [row["brand"] for row in coverage["similar_names_not_matched"]] == ["Zyprexa Something"]


def test_a_partial_answer_keeps_the_wait_the_source_asked_for() -> None:
    busy = cli.nzfetch.FetchError("HTTP 503")
    busy.retry_after = "417"
    code, result, _ = run_cli(FakeMedsafe(product_error=busy), "medicine", "Zypine", "--json")
    lookup = result["query"]["coverage"]["ingredient_lookup"]
    assert code == 0 and result["data"] and (lookup["status"], lookup["retry_after"]) == ("failed", "417"), lookup
    assert "retry after: 417" in run_cli(FakeMedsafe(product_error=busy), "medicine", "Zypine")[1]["text"]


def test_one_notice_under_two_names_is_kept() -> None:
    _, result, _ = run_cli(FakeMedsafe(), "medicine", "olanzapine", "--json")
    assert [row["brand"] for row in result["data"] if row["id"] == "33362"] == ["Zypine", "Zypine Twin Pack"]


def test_empty_result_never_reads_as_no_recall() -> None:
    code, result, _ = run_cli(FakeMedsafe(), "medicine", "zzqq", "--json")
    coverage, warnings = result["query"]["coverage"], " ".join(result["warnings"])
    assert code == 0 and result["data"] == [] and coverage["complete"] is False
    assert coverage["ingredient_lookup"]["status"] == "no_products"
    assert "not proof that no recall exists" in warnings and "not medical advice" in warnings
    _, human, _ = run_cli(FakeMedsafe(), "medicine", "zzqq")
    assert "not proof that no recall exists" in human["text"]


def test_failed_lookup_is_partial_or_an_error() -> None:
    blocked = cli.nzfetch.Blocked("challenge")
    code, _, err = run_cli(FakeMedsafe(product_error=blocked), "medicine", "olanzapine", "--json")
    assert code == 4 and "blocked" in err
    code, result, _ = run_cli(FakeMedsafe(product_error=blocked), "medicine", "Zypine", "--json")
    assert code == 0 and result["data"] and result["query"]["coverage"]["complete"] is False
    assert any(text.startswith("PARTIAL") for text in result["warnings"])
    for page in (PRODUCT_PAGE.replace("13 records", "14 records"), PRODUCT_PAGE.replace("Active ingredients", "Actives")):
        code, _, err = run_cli(FakeMedsafe(products=page), "medicine", "olanzapine", "--json")
        assert code == 6 and "source_schema_failure" in err


def test_ignored_search_and_unknown_id_fail_closed() -> None:
    code, _, _ = run_cli(FakeMedsafe(heading="something else"), "medicine", "Zypine", "--json")
    assert code == 6
    code, _, err = run_cli(FakeMedsafe(), "recall", "99999", "--json")
    assert code == 6 and "not proof" in err
    code, _, _ = run_cli(FakeMedsafe(), "medicine", "--json", "--", "--")
    assert code == 2


def test_whole_brand_names_only() -> None:
    match = cli.match_brand
    assert match("Zypine", "Zypine® ODT") is None and match("Coversylium", "Coversyl") is None
    assert match("ZANTAC", "Zantac") == "same_name" and match("Zantac", "Zantac 150") == "same_name_without_strength"
    assert match("Sample packs of Zantac tablets", "Zantac") == "brand_within_notice_name"
    assert match("Vitamin PC pack", "PC") is None
    items = [{"names": ["A"], "active_ingredients": "Adrenaline"}, {"names": ["B"], "active_ingredients": "Noradrenaline"}]
    assert cli.select_ingredient_products(items, "adrenaline") == (items[:1], ["Noradrenaline"])
    # Medsafe knows adrenaline is epinephrine, though the word is not in the row.
    assert cli.select_ingredient_products(items, "epinephrine") == (items, [])


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
        for name, test in list(globals().items()):
            if name.startswith("test_") and callable(test):
                test()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
