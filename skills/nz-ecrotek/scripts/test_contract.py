#!/usr/bin/env python3
"""Check Ecrotek category listings without network access."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
SLUG = "hiveware-frames"


def page(key, nav=True):
    return ("".join(DATA["menu"]) + DATA["active"] + '</li><ul class="product-list grid-row">'
            + "".join(DATA[key]) + "</ul>" + (DATA[key + "nav"] if nav else "") + "</html>")


FIRST = page("ecrotek")
LAST = page("ec2")


EMPTY = (ROOT / "tests/fixtures/empty.html").read_text()
EMPTY_SLUG = "extraction-pollen-dryers"


FEATURED = ('<ul class="filter-category-list filter-category-list--featured"> '
            '<li class="filter-category active"> <a href="/products/new">'
            '<i class="icon icon--new"></i> New Products</a> </li> '
            '<li class="filter-category "> <a href="/products/hot-deals">'
            '<i class="icon icon--hot-deal"></i> Hot Deals</a> </li> </ul>')


class Checks(unittest.TestCase):
    def ask(self, *args, source=FIRST, code=0):
        with patch.object(cli, "SIZE", 2), patch.object(cli, "MIN_CATEGORIES", 2), \
                patch.object(cli, "fetch_page", side_effect=[source]):
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_examples(self):
        cats = self.ask("categories", "--query", "plastic")
        self.assertEqual(cats["meta"]["total"], 2)
        self.assertEqual(cats["results"][0]["slug"], SLUG + "-plastic")
        data = self.ask("products", SLUG)
        self.assertIsNone(data["meta"]["updated_at"])
        self.assertIn("stock unknown", data["meta"]["scope"])
        self.assertIsNone(data["meta"]["total"])
        self.assertEqual(data["meta"]["next_page"], 2)
        one, two = data["results"]
        self.assertEqual(one["price_dollars_ex_gst"], "4.60")
        self.assertEqual(one["button_label"], "Add to cart")
        self.assertEqual(two["enquiry_note"], "CONTACT FOR AVAILABILITY")
        self.assertEqual(self.ask("products", SLUG, "--query", "frap3w")["results"], [two])
        last = self.ask("products", SLUG, "--page", "2", source=LAST)
        self.assertIsNone(last["meta"]["next_page"])
        self.assertTrue(last["meta"]["partial"])
        self.assertFalse(last["meta"]["paging_complete"])
        self.assertIn("?pageNum=2", last["meta"]["source_url"])
        self.assertEqual(last["results"][0]["price_dollars_ex_gst"], "1078.92")
        self.assertIn("Special Order", last["results"][0]["enquiry_note"])
        single = self.ask("products", SLUG, source=page("ecrotek", False))
        self.assertTrue(single["meta"]["paging_complete"])

    def test_shared_product_link(self):
        shared = FIRST.replace("/product/beetek-3-4d-hoffman-plastic-frames-waxed-30g",
                               "/product/beetek-full-depth-plastic-frame-waxed-30g")
        one, two = self.ask("products", SLUG, source=shared)["results"]
        self.assertEqual(one["product_url"], two["product_url"])
        self.assertEqual([one["master_sku"], two["master_sku"]], ["FRAPFWAX30G", "FRAP3WAX30G"])
        self.ask("products", SLUG, source=FIRST.replace("FRAP3WAX30G", "FRAPFWAX30G"), code=6)

    def test_empty_category(self):
        data = self.ask("products", EMPTY_SLUG, source=EMPTY)
        self.assertEqual(data["meta"]["total"], 0)
        self.assertTrue(data["meta"]["paging_complete"])
        self.ask("products", EMPTY_SLUG, source=EMPTY.replace("No results were found.", "Error"), code=6)
        self.ask("products", EMPTY_SLUG, source=EMPTY.replace("</html>", DATA["ecroteknav"] + "</html>"), code=6)
        beyond = (ROOT / "tests/fixtures/out-of-range.html").read_text()
        self.ask("products", SLUG, "--page", "99", source=beyond, code=6)
        self.ask("products", EMPTY_SLUG, "--page", "2", source=EMPTY, code=6)
        self.ask("products", SLUG, source=EMPTY, code=6)

    def test_redirect(self):
        for final, code in ((cli.SOURCE_URL + "/?pageNum=2", 0), (cli.SOURCE_URL, 6),
                            (cli.SOURCE_URL + "?pageNum=1", 6)):
            with patch.object(cli, "SIZE", 2), patch.object(cli, "MIN_CATEGORIES", 2), \
                    patch.object(cli.nzfetch, "fetch_bytes", return_value=(LAST.encode(), "", final)):
                data = cli.read(["products", SLUG, "--page", "2"])
                self.assertEqual(data.get("error", {}).get("code", 0), code)

    def test_normalised_identifiers(self):
        cats = self.ask("categories", "--query", "“hīveware–frames–plastic”")
        self.assertEqual([r["slug"] for r in cats["results"]], [SLUG + "-plastic"])
        data = self.ask("products", "“Hīveware—Frames”", "--query", "‘FRĀP3WAX30G’")
        self.assertEqual(data["meta"]["source_url"], cli.SOURCE_URL)
        self.assertEqual([r["master_sku"] for r in data["results"]], ["FRAP3WAX30G"])

    def test_featured(self):
        source = FEATURED + page("ecrotek", False).replace(DATA["active"], "")
        cats = self.ask("categories", "--query", "deals", source=source)
        self.assertEqual(cats["meta"]["total"], 4)
        self.assertEqual(cats["results"][0]["slug"], "hot-deals")
        self.assertEqual(self.ask("products", "new", source=source)["meta"]["category"], "New Products")
        self.ask("products", "hot-deals", source=source, code=6)
        self.ask("products", "new", source=FEATURED + FIRST, code=6)
        self.ask("categories", source=source.replace("</ul>", "", 1), code=6)
        empty = FEATURED + EMPTY.replace("js-nav-cat active", "js-nav-cat ")
        empty = '<li class="item catnav-maintenance">Equipment</li>' + empty
        self.assertEqual(self.ask("products", "new", source=empty)["results"], [])
        self.ask("products", "hot-deals", source=empty, code=6)
        for outage in ("Server Error", "Down for <b>maintenance</b>", "Service&nbsp;unavailable"):
            self.ask("products", "new", source=empty.replace("</html>", outage + "</html>"), code=6)

    def test_bad_links(self):
        source = FIRST.replace('data-title="Plastic"', 'data-title="Other"')
        data = self.ask("categories", source=source)
        self.assertEqual([r["slug"] for r in data["results"]], [SLUG])
        self.assertTrue(data["meta"]["partial"])
        self.assertEqual(data["meta"]["skipped_count"], 1)
        self.assertIn("hiveware-frames-plastic", data["meta"]["skipped"][0])
        self.ask("categories", "--query", "plastic", source=source, code=6)
        self.ask("products", SLUG + "-plastic", source=source, code=6)
        self.assertEqual(self.ask("products", SLUG, source=source)["meta"]["returned"], 2)
        dup = FIRST.replace(DATA["menu"][1], DATA["menu"][1] * 2)
        self.assertEqual(self.ask("categories", source=dup)["meta"]["skipped_count"], 2)
        featured = FEATURED.replace("Hot Deals", " ") + FIRST
        self.assertIn("Featured category", self.ask("categories", source=featured)["meta"]["skipped"][0])

    def test_damaged_items(self):
        for old, new, bad in [("+GST", "incl.", "FRAPFWAX30G"), ("$4.60", "$0.00", "FRAPFWAX30G"),
                              ("Add to cart", "Sold", "FRAPFWAX30G"),
                              ('class="out-of-stock"', 'class="alert"', "FRAP3WAX30G")]:
            with self.subTest(old=old):
                source = FIRST.replace(old, new, 1)
                data = self.ask("products", SLUG, source=source)
                self.assertEqual(len(data["results"]), 1)
                self.assertNotEqual(data["results"][0]["master_sku"], bad)
                meta = data["meta"]
                self.assertEqual((meta["page_count"], meta["next_page"], meta["skipped_count"]), (2, 2, 1))
                self.assertIn(bad, meta["skipped"][0])
                self.ask("products", SLUG, "--query", bad, source=source, code=6)
        self.ask("products", SLUG, source=FIRST.replace("+GST", "incl."), code=6)
        single = page("ecrotek", False).replace("+GST", "incl.", 1)
        meta = self.ask("products", SLUG, source=single)["meta"]
        self.assertTrue(meta["partial"] and meta["paging_complete"])
        with patch.object(cli, "MIN_CATEGORIES", 2), patch.object(cli, "fetch_page", return_value=single), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["products", SLUG]), 0)
        self.assertIn("Skipped 1", out.getvalue())
        self.assertIn("FRAPFWAX30G", out.getvalue())
        duplicate = page("ecrotek", False).replace(DATA["ecrotek"][0], DATA["ecrotek"][0] * 2)
        with patch.object(cli, "MIN_CATEGORIES", 2), patch.object(cli, "fetch_page", return_value=duplicate):
            data = cli.read(["products", SLUG])
        self.assertEqual(data["meta"]["skipped_count"], 2)
        self.assertEqual([r["master_sku"] for r in data["results"]], ["FRAP3WAX30G"])

    def test_duplicates_with_one_damaged_copy(self):
        broken = DATA["ecrotek"][0].replace("+GST", "incl.")
        source = FIRST.replace(DATA["ecrotek"][1], broken)
        self.ask("products", SLUG, source=source, code=6)
        source = page("ecrotek", False).replace(DATA["ecrotek"][0], broken + DATA["ecrotek"][0])
        with patch.object(cli, "MIN_CATEGORIES", 2), patch.object(cli, "fetch_page", return_value=source):
            data = cli.read(["products", SLUG])
        self.assertEqual(data["meta"]["skipped_count"], 2)
        self.assertEqual([r["master_sku"] for r in data["results"]], ["FRAP3WAX30G"])

    def test_ambiguous_link_with_one_damaged_copy(self):
        broken = DATA["menu"][0].replace('data-title="Frames"', 'data-title="Other"')
        source = broken + FIRST
        data = self.ask("categories", source=source)
        self.assertEqual(data["meta"]["skipped_count"], 2)
        self.assertEqual([r["slug"] for r in data["results"]], [SLUG + "-plastic"])
        self.ask("products", SLUG, source=source, code=6)

    def test_changed(self):
        for old, new in [("</html>", ""),
                         ('next item ', 'next item disabled'), ('item active', 'item'),
                         ('data-slug="hiveware-frames"', 'data-slug="x"'),
                         ("product-list-item", "other"), ("js-nav-link", "other")]:
            with self.subTest(old=old):
                self.assertIn(old, FIRST)
                self.ask("products", SLUG, source=FIRST.replace(old, new, 1), code=6)
        self.ask("products", SLUG, source=FIRST.replace(DATA["ecrotek"][1], ""), code=6)
        single = page("ecrotek", False)
        for link in ('<a rel = "next">More</a>', '<a href="?sort=a&amp;pageNum=2">More</a>'):
            self.ask("products", SLUG, source=single.replace("</html>", link + "</html>"), code=6)
        self.ask("products", SLUG, "--page", "2", code=6)
        self.ask("products", SLUG, source="", code=6)

    def test_failures(self):
        for arg in ("zzz", "../../", ""):
            self.ask("products", arg, code=2)
        self.ask("products", SLUG, "--page", "0", code=2)
        self.ask("products", SLUG, "--query", "missing", code=2)
        self.ask("categories", "--query", " ", code=2)
        self.ask("categories", source=cli.nzfetch.Blocked("wall"), code=4)
        self.ask("categories", source=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask("categories", source=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


def check_empty():
    panel, = [line for line in EMPTY.splitlines() if 'class="js-product-list"' in line]
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "MIN_CATEGORIES", 2), \
                patch.object(cli, "fetch_page", return_value=EMPTY):
            assert cli.main(["products", EMPTY_SLUG] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No products listed" in out.getvalue()
    for body in ("<!--" + panel + "-->", "<script>" + panel + "</script>", panel + "<a rel='next'>Next</a>",
                 panel + "Unable to load"):
        with patch.object(cli, "MIN_CATEGORIES", 2), \
                patch.object(cli, "fetch_page", return_value=EMPTY.replace(panel, body)):
            assert cli.read(["products", EMPTY_SLUG])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("catalogue tests failed")
    report["checks"].append("catalogue fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
