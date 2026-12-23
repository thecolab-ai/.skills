#!/usr/bin/env python3
"""Offline tests using small trimmed register rows and synthetic PDFs."""
import contextlib
import io
import json
import unittest
import zlib
from pathlib import Path
from unittest import mock

import cli
import source
from pdf_text import PdfError, read_pdf
from source import Page, SkillError

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
CSV = (FIXTURES / "register.csv").read_bytes()
PRODUCT = (FIXTURES / "product.html").read_text(encoding="utf-8")
LANDING = (FIXTURES / "landing.html").read_text(encoding="utf-8")
NOW = "2026-12-22T00:00:00Z"
COLUMN = "Date of registration"


def pdf(*pages: str, font: str = "/Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding", pack: bool = True) -> bytes:
    """Build a small PDF from raw page content streams."""
    kids = " ".join(f"{10 + 2 * i} 0 R" for i in range(len(pages)))
    out = [b"%PDF-1.4", b"1 0 obj <</Type/Catalog/Pages 2 0 R>> endobj",
           f"2 0 obj <</Type/Pages/Count {len(pages)}/Kids[{kids}]/Resources<</Font<</F1 3 0 R>>>>>> endobj".encode(),
           f"3 0 obj <</Type/Font/Subtype{font}>> endobj".encode()]
    for i, content in enumerate(pages):
        raw = content.encode("latin1")
        raw = zlib.compress(raw) if pack else raw
        out.append(f"{10 + 2 * i} 0 obj <</Type/Page/Parent 2 0 R/Contents {11 + 2 * i} 0 R>> endobj".encode())
        out.append(f"{11 + 2 * i} 0 obj <</Length {len(raw)}{'/Filter/FlateDecode' if pack else ''}>>\nstream\n".encode() + raw + b"\nendstream endobj")
    return b"\n".join([*out, b"trailer <</Root 1 0 R>>", b"%%EOF"])


def at(x: float, y: float, text: str) -> str:
    return f"BT /F1 10 Tf 1 0 0 1 {x} {y} Tm ({text}) Tj ET\n"


class RegisterTests(unittest.TestCase):
    def test_flat_rows_become_products(self):
        products = cli.parse_register(CSV, COLUMN)
        self.assertEqual(list(products), ["A006199", "V009708", "P000001"])
        dectomax = products["A006199"]
        self.assertEqual(dectomax["product_types"], ["Endoparasiticide", "Ectoparasiticide"])
        self.assertEqual(dectomax["active_ingredients"], [{"ingredient": "DORAMECTIN", "content": "10.00", "unit": "g/litre"}])
        self.assertEqual(dectomax["registration_date"], "1994-07-29")
        # Real rows contain unescaped quotes and line breaks.
        self.assertIn("solution (1.5g/kg", products["V009708"]["active_ingredients"][0]["ingredient"])
        self.assertIn('"Plus"', products["P000001"]["trade_name"])

    def test_missing_values_stay_missing(self):
        item = cli.parse_register(CSV, COLUMN)["P000001"]
        self.assertIsNone(item["registration_date"])
        self.assertIsNone(item["nz_agent"])
        self.assertEqual(item["active_ingredients"], [{"ingredient": "WATER", "content": None, "unit": None}])

    def test_registrant_names_are_returned_as_published(self):
        registrant = cli.parse_register(CSV, COLUMN)["P000001"]["registrant"]
        self.assertTrue(registrant)
        self.assertIn(registrant.encode(), CSV)
        self.assertEqual(cli.published_name("  Jane   Example "), "Jane Example")
        self.assertIsNone(cli.published_name(" "))

    def test_changed_or_truncated_file_fails(self):
        for broken in (CSV.replace(b"Trade Name", b"Name"), CSV.replace(b',"g/litre"', b"", 1), CSV[:-40], b"<html>",
                       CSV.replace(b"29/07/1994", b"1994-07-29"), CSV.replace(b'"A006199"', b'"6199"', 1)):
            with self.assertRaises(SkillError) as caught:
                cli.parse_register(broken, COLUMN)
            self.assertEqual(caught.exception.code, 6)

    def test_header_only_cancelled_file_is_empty_not_broken(self):
        head = b",".join(c.encode() for c in cli.COLUMNS) + b",Date of cancellation\r\n"
        self.assertEqual(len(cli.parse_register(head, "Date of cancellation")), 0)

    def test_landing_page(self):
        info = cli.parse_landing(LANDING)
        self.assertEqual(info["updated"], "2026-12-21 23:50 NZ time")
        self.assertNotIn("jsessionid", info["register"] + info["cancelled"])
        for gone in ("Updated 21", "Entire register", "Cancelled registrations", "_action=search"):
            with self.assertRaises(SkillError):
                cli.parse_landing(LANDING.replace(gone, "x"))
        self.assertIn("STALE", cli.freshness({**info, "updated_date": "2020-01-01"})[0])

    def test_product_page(self):
        item = cli.parse_details(PRODUCT, "P007250")
        self.assertEqual((item["trade_name"], item["status"]), ("Proline", "ACVM Registered"))
        self.assertEqual(len(item["labels"]), 1)
        self.assertEqual(len(item["decision_documents"]), 1)
        self.assertEqual([c["id"] for c in item["conditions"]], ["60", "84"])
        self.assertNotIn("Example Road", json.dumps(item))  # the address is never returned
        self.assertNotIn("jsessionid", json.dumps(item))
        for broken in (PRODUCT.replace("P007250", "P007251"), PRODUCT.replace("Documents</h2>", "Files</h2>"),
                       PRODUCT.replace(">Content<", ">Strength<"), PRODUCT.replace(">Status<", ">State<"), "Access Not Permitted",
                       PRODUCT.replace('_action=document', '_action=file', 1)):
            with self.assertRaises(SkillError):
                cli.parse_details(broken, "P007250")


class LabelTests(unittest.TestCase):
    def quote(self, data: bytes, count: int = 20, topic: str = "withholding") -> dict:
        with mock.patch.object(cli, "fetch", return_value=Page(data, NOW)):
            return cli.read_label({"document": "x.pdf", "url": "https://eatsafe.nzfsa.govt.nz/x"}, cli.TOPICS[topic], count)

    def test_quotes_label_words_exactly(self):
        got = self.quote(pdf(at(50, 700, "WITHHOLDING PERIODS") + at(50, 688, "Meat: 35 days") + at(50, 676, "Milk: 8 milkings")))
        self.assertEqual(got["result"], "quoted from the label")
        self.assertEqual(got["passages"][0]["quote"], ["WITHHOLDING PERIODS", "Meat: 35 days", "Milk: 8 milkings"])
        self.assertFalse(got["passages"][0]["side_by_side_text"])

    def test_columns_are_never_joined(self):
        got = self.quote(pdf(at(50, 700, "Withholding period") + at(350, 700, "Dose") + at(50, 688, "Meat: 35 days") + at(350, 690, "Cattle 42 mL")))
        self.assertEqual(got["passages"][0]["quote"], ["Withholding period | Dose", "Meat: 35 days | Cattle 42 mL"])
        got = self.quote(pdf(at(50, 700, "Withholding period") + at(350, 694, "Cattle 42 mL") + at(50, 688, "Meat: 35 days")))
        self.assertEqual(got["passages"][0]["quote"], ["Withholding period", "| Cattle 42 mL", "Meat: 35 days"])
        self.assertTrue(got["passages"][0]["side_by_side_text"])

    def test_passage_runs_onto_the_next_page(self):
        got = self.quote(pdf(at(50, 60, "WITHHOLDING PERIODS"), at(50, 700, "Meat: 35 days")))
        self.assertEqual((got["passages"][0]["pages"], got["passages"][0]["quote"][-1]), ([1, 2], "Meat: 35 days"))

    def test_second_match_extends_the_passage(self):
        rows = "".join(at(50, 700 - 12 * i, t) for i, t in enumerate(("Withholding: see below", "a", "WITHHOLDING PERIODS", "Meat:", "91 days", "z")))
        got = self.quote(pdf(rows), count=3)
        self.assertEqual(len(got["passages"]), 1)
        self.assertIn("91 days", got["passages"][0]["quote"])
        self.assertTrue(got["passages"][0]["label_continues"])

    def test_unreadable_labels_are_not_found(self):
        scanned = pdf("q 100 0 0 100 0 0 cm Q")
        hidden = pdf("BT 3 Tr /F1 10 Tf 50 700 Td (WITHHOLDING Meat: 85 days) Tj ET")
        unmapped = pdf(at(50, 700, "WITHHOLDING"), font="/Type0 /BaseFont /X /Encoding /Identity-H")
        for data in (scanned, hidden, unmapped, b"<html>blocked</html>", pdf(at(1, 1, "a")).replace(b"trailer <<", b"trailer <</Encrypt 9 0 R"),
                     pdf(at(50, 700, "WITHHOLDING 35 days"))[:420]):
            got = self.quote(data)
            self.assertEqual((got["result"], got["passages"]), ("not found on the label", []))
            self.assertTrue(got["reason"])

    def test_unreadable_character_in_a_passage_refuses_it(self):
        broken = "/Type1 /BaseFont /X /Encoding <</BaseEncoding/WinAnsiEncoding /Differences[51 /g17]>>"
        data = pdf(at(50, 700, "WITHHOLDING PERIOD") + at(50, 688, "Meat: 35 days"), font=broken)
        got = self.quote(data)
        self.assertEqual((got["result"], got["passages"]), ("not found on the label", []))
        self.assertIn("could not be read", got["unreadable_pages"][0]["why"])

    def test_one_unreadable_page_makes_the_quote_partial(self):
        got = self.quote(pdf(at(50, 700, "WITHHOLDING PERIOD: NIL"), "q Q"))
        self.assertEqual(got["result"], "quoted from part of the label")
        self.assertIn("may be missing", got["reason"])

    def test_real_label_spellings(self):
        for words in ("MEAT WITHOLDING PERIOD: 63 days", "Meat WHP: 63 Days", "With-holding: 63 days", "Withdrawal period 63 days"):
            self.assertEqual(self.quote(pdf(at(50, 700, words)))["passages"][0]["quote"], [words])

    def test_picture_page_with_a_little_text(self):
        data = pdf(at(50, 700, "PANTONE 375") + "BI /W 1 /H 1 ID x EI ")
        self.assertEqual(self.quote(data)["unreadable_pages"], [{"page": 1, "why": "most of the page is a picture"}])

    def test_a_picture_on_a_page_of_text_is_named(self):
        """Regression: a withholding table pasted in as a picture was not mentioned, and the label was called complete."""
        words = "".join(at(50, 700 - 12 * i, "Keep out of reach of children and animals") for i in range(8))
        image = b"\n9 0 obj <</Subtype/Image%s/Length 1>>\nstream\nx\nendstream endobj"
        def label(draw: str, mask: bytes = b"/Width 1/Height 1", text: str = words) -> dict:
            return self.quote(pdf(text + draw).replace(b"/Resources<<", b"/Resources<</XObject<</X 9 0 R>>") + image % mask)
        strip = "q 125 0 0 36 50 300 cm /X Do Q "  # Regression: a strip this size can hold a direction, but was not mentioned.
        table, tile, bullet = "q 300 0 0 100 50 300 cm /X Do Q ", "q 40 0 0 40 50 300 cm /X Do Q ", "q 12 0 0 12 50 300 cm /X Do Q "
        plain = b"/Width 1/Height 1"
        stamp = b"/SMask 8 0 R/Filter/DCTDecode/Width 1000/Height 1264"
        # Regression: any see-through picture drawn last was taken for MPI's stamp, so directions saved that way were not mentioned.
        others = [plain + b"/SMask 8 0 R", b"/SMask 8 0 R/Filter/FlateDecode/Width 1000/Height 1264", stamp.replace(b"1264", b"400"), stamp.replace(b"/SMask 8 0 R", b"")]
        for draw, mask, found in ((table, plain, [1]), (tile * 4, plain, [1]), (strip, plain, [1]), (bullet, plain, []), (table, stamp, []), (table * 2, stamp, [1]),
                                  *((table, other, [1]) for other in others)):
            got = label(draw, mask)
            self.assertEqual((got["pages_with_pictures"], "page(s) 1 also have pictures" in got["reason"]), (found, bool(found)), draw)
        got = label(table, text=words + at(50, 500, "WITHHOLDING PERIOD: 7 days"))
        self.assertEqual((got["result"], got["pages_with_pictures"]), ("quoted from the label", [1]))
        self.assertIn("may hold more label text", got["reason"])

    def test_no_matching_words(self):
        got = self.quote(pdf(at(50, 700, "Keep out of reach of children")))
        self.assertEqual(got["result"], "not found on the label")
        self.assertIn("worded differently", got["reason"])

    def test_newest_revision_of_the_file_wins(self):
        data = pdf(at(50, 700, "Withholding 7 days"), pack=False)
        update = at(50, 700, "Withholding 63 days")
        data += f"\n11 0 obj <</Length {len(update)}>>\nstream\n{update}\nendstream endobj\n".encode()
        self.assertEqual(self.quote(data)["passages"][0]["quote"], ["Withholding 63 days"])

    def test_hidden_layer_is_left_out(self):
        text = at(50, 700, "Withholding 7 days").replace("BT", "/OC /Old BDC BT").replace("ET", "ET EMC") + at(50, 680, "Withholding 63 days")
        data = pdf(text).replace(b"/Pages 2 0 R", b"/Pages 2 0 R /OCProperties<</OCGs[5 0 R]/D<</OFF[5 0 R]>>>>").replace(
            b"/Resources<<", b"/Resources<</Properties<</Old 5 0 R>>") + b"\n5 0 obj <</Type/OCG/Name(Old)>> endobj"
        self.assertEqual(self.quote(data)["passages"][0]["quote"], ["Withholding 63 days"])
        shown = self.quote(data.replace(b"/OFF[5 0 R]", b"/ON[5 0 R]"))
        self.assertEqual(shown["passages"][0]["quote"], ["Withholding 7 days", "Withholding 63 days"])

    SEVEN, SIXTY = at(50, 700, "WITHHOLDING PERIOD: 7 days"), at(50, 680, "WITHHOLDING PERIOD: 63 days")

    def refused(self, stream: str, change=lambda data: data) -> None:
        """The hidden 7 days is left out, the visible 63 days is quoted, and the answer is marked as partial."""
        got = self.quote(change(pdf(stream)))
        self.assertNotIn("7 days", json.dumps(got["passages"]))
        self.assertIn("may not be visible", " ".join(u["why"] for u in got["unreadable_pages"]))
        self.assertEqual(got["result"], "quoted from part of the label" if got["passages"] else "not found on the label")
        self.assertIn([p["quote"] for p in got["passages"]], ([], [["WITHHOLDING PERIOD: 63 days"]]))

    def test_text_hidden_by_clipping_is_never_quoted(self):
        seven, sixty = self.SEVEN, self.SIXTY
        for name, hidden in {
            "tiny rectangle": f"q 0 0 1 1 re W n {seven} Q",
            "even-odd rule": f"q 0 0 1 1 re W* n {seven} Q",
            "clip set before q": f"q 0 0 1 1 re W n q {seven} Q Q",
            "half a line": f"q 0 0 140 800 re W n {seven} Q",
            "cut through the letters": f"q 0 703 600 90 re W n {seven} Q",
            "two rectangles that never meet": f"q 0 0 600 100 re W n 0 600 600 200 re W n {seven} Q",
            "scaled clip": f"q .001 0 0 .001 0 0 cm 0 0 600 800 re W n 1000 0 0 1000 0 0 cm {seven} Q",
            "triangle": f"q 0 0 m 600 0 l 0 600 l h W n {seven} Q",
            "curve": f"q 40 690 m 300 690 300 720 40 695 c h W n {seven} Q",
            "hole in the clip": f"q 0 0 600 800 re 40 690 400 30 re W* n {seven} Q",
            "clip with no path": f"q W n {seven} Q",
            "clip to letters": f"q BT /F1 10 Tf 5 Tr 1 0 0 1 50 750 Tm (X) Tj ET 0 Tr {seven} Q",
            "outside the page": at(50, 900, "WITHHOLDING PERIOD: 7 days"),
        }.items():
            with self.subTest(name):
                self.refused(f"{hidden} {sixty}")

    def test_text_hidden_in_other_ways_is_never_quoted(self):
        seven, sixty = self.SEVEN, self.SIXTY
        state = lambda values: lambda data: data.replace(b"/Resources<<", b"/Resources<</ExtGState<</G <<" + values + b">>>>")  # noqa: E731
        form = lambda values: lambda data: data.replace(b"/Resources<<", b"/Resources<</XObject<</X 9 0 R>>") + (  # noqa: E731
            f"\n9 0 obj <</Subtype/Form{values}/Length {len(seven)}>>\nstream\n{seven}\nendstream endobj".encode())
        for name, stream, change in (
            ("white box on top", f"{seven} 1 g 40 690 400 30 re f 0 g {sixty}", bytes),
            ("picture on top", f"{seven} q 400 0 0 30 40 690 cm BI /W 1 /H 1 ID x EI Q {sixty}", bytes),
            ("struck out", f"{seven} 40 703 m 400 703 l S {sixty}", bytes),
            ("struck out with a thin box", f"{seven} 40 703 300 1 re f {sixty}", bytes),
            ("white on the bare page", f"1 g {seven} 0 g {sixty}", bytes),
            ("light grey on the bare page", f".85 g {seven} 0 g {sixty}", bytes),
            ("white in another colour model", f"0 0 0 0 k {seven} 0 g {sixty}", bytes),
            ("same colour as its box", f"1 0 0 rg 40 690 400 30 re f {seven} 0 g {sixty}", bytes),
            ("white outline only", f"1 G 1 Tr {seven} 0 Tr {sixty}", bytes),
            ("transparent", f"q /G gs {seven} Q {sixty}", state(b"/ca 0")),
            ("masked", f"q /G gs {seven} Q {sixty}", state(b"/SMask<</S/Alpha>>")),
            ("blended away", f"q /G gs {seven} Q {sixty}", state(b"/BM/Screen")),
            ("blended away, from a list", f"q /G gs {seven} Q {sixty}", state(b"/BM[/Difference/Normal]")),
            ("over a blended box", f"q /G gs 0 g 40 690 400 30 re f Q {seven} {sixty}", state(b"/BM/Difference")),
            ("too small to see", f"q .01 0 0 .01 50 700 cm {seven} Q {sixty}", bytes),
            ("form frame", f"/X Do {sixty}", form("/BBox[0 0 1 1]")),
            ("form with no frame", f"/X Do {sixty}", form("")),
            ("white passed on to a form", f"1 g /X Do 0 g {sixty}", form("/BBox[0 0 600 800]")),
            ("crop box", seven + sixty, lambda data: data.replace(b"/Count", b"/MediaBox[0 0 600 800]/CropBox[0 0 600 690]/Count")),
        ):
            with self.subTest(name):
                self.refused(stream, change)

    def test_a_group_is_drawn_the_way_the_page_says(self):
        """Regression: text inside a group reset the blend for itself and was quoted, though the whole group was blended away."""
        seven, sixty = self.SEVEN, self.SIXTY
        inside = f"/N gs {seven}"
        for outer, group, seen in (
            ("/BM/Screen", "/Group<</S/Transparency/I true>>", False),
            ("/ca .1", "/Group<</S/Transparency>>", False),
            ("/SMask<</S/Alpha>>", "/Group<</S/Transparency>>", False),
            ("/BM/Normal", "/Group<</S/Transparency>>", True),
            ("/BM/Screen", "", True),  # not a group, so the text's own setting is the one that counts
        ):
            def change(data):
                data = data.replace(b"/Resources<<", f"/Resources<</ExtGState<</G <<{outer}>>/N <</BM/Normal/ca 1/SMask/None>>>>/XObject<</X 9 0 R>>".encode())
                return data + f"\n9 0 obj <</Subtype/Form/BBox[0 0 600 800]{group}/Length {len(inside)}>>\nstream\n{inside}\nendstream endobj".encode()
            with self.subTest(outer=outer, group=group):
                if seen:
                    got = self.quote(change(pdf(f"q /G gs /X Do Q {at(50, 500, 'Keep out of reach of children')}")))
                    self.assertEqual(got["passages"][0]["quote"][0], "WITHHOLDING PERIOD: 7 days")
                else:
                    self.refused(f"q /G gs /X Do Q {sixty}", change)

    def test_text_over_a_picture_is_not_quoted(self):
        """Regression: black text on a black picture was quoted, though nobody could read it on the label."""
        seven, plain = self.SEVEN, "".join(at(50, 600 - 12 * n, "Shake well before use and keep out of reach of children.") for n in range(6))
        dark = "q 360 0 0 30 40 690 cm BI /W 1 /H 1 /BPC 8 /CS /G ID \0 EI Q "
        dots = "q {} 360 0 0 30 40 690 cm BI /W 8 /H 1 /IM true /BPC 1 ID U EI Q "
        for name, stream, seen in (
            ("picture behind", f"{dark}{seven}{plain}", False),
            ("shading behind", f"q 40 690 360 30 re W n /Sh1 sh Q {seven}{plain}", False),
            ("dots of the text's own colour", f"{dots.format('0 g')}{seven}{plain}", False),
            ("picture behind, then a white box", f"{dark}1 g 40 690 360 30 re f 0 g {seven}{plain}", True),
            ("picture elsewhere", f"q 1 0 0 1 0 -400 cm {dark} Q {seven}{plain}", True),
            ("red watermark dots behind", f"{dots.format('1 0.5 0.5 rg')}{seven}{plain}", True),
        ):
            with self.subTest(name):
                got = self.quote(pdf(stream))
                if seen:
                    self.assertEqual((got["result"], got["passages"][0]["quote"][0]), ("quoted from the label", "WITHHOLDING PERIOD: 7 days"))
                else:
                    self.assertEqual(got["passages"], [])
                    self.assertIn("over a picture" if "dots" not in name else "same colour", got["unreadable_pages"][0]["why"])

    def test_visible_text_is_still_quoted(self):
        seven = self.SEVEN
        for name, stream in {
            "clip around the page": f"q 0 0 612 792 re W n {seven} Q",
            "clip around the line": f"q 48 697 300 12 re W* n {seven} Q",
            "clip drawn point by point": f"q 40 690 m 40 720 l 400 720 l 400 690 l h W n {seven} Q",
            "rounded clip": f"q 60 660 m 400 660 l 420 660 420 740 400 740 c 30 740 l 20 740 20 660 30 660 c h W n {seven} Q",
            "one of two clip boxes": f"q 0 0 600 100 re 40 690 400 30 re W n {seven} Q",
            "clip ended by Q": f"q 0 0 1 1 re W n Q {seven}",
            "path that only paints": f"0 0 1 1 re f {seven}",
            "white on a dark box": f"0 0 1 rg 40 690 400 30 re f 1 g {seven}",
            "box underneath": f"1 g 0 0 612 792 re f 0 g {seven}",
            "underlined": f"{seven} 40 698 m 400 698 l S",
            "box elsewhere": f"{seven} 1 g 40 100 400 30 re f",
            "bold by printing twice": seven + seven,
        }.items():
            with self.subTest(name):
                got = self.quote(pdf(stream))
                self.assertEqual((got["result"], [p["quote"] for p in got["passages"]]), ("quoted from the label", [["WITHHOLDING PERIOD: 7 days"]]))

    def test_overprinted_text_and_thick_rules(self):
        """Ink laid over or under the letters counts, whether it is a box, a thick line or more text."""
        zero, box = at(50, 500, "Withholding period: 0 days"), "40 495 260 20 re f "
        banner = lambda colour: f"{colour} 30 w 40 501 m 300 501 l S\n"  # noqa: E731
        for name, stream in {
            "black on a black rule": banner("0 G") + zero,
            "white over black": zero + "1 g\n" + zero,
            "white over black, a little off": zero + "1 g\n" + at(51, 500.5, "Withholding period: 0 days"),
            "other white words over it": zero + "1 g\n" + at(50, 500, "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"),
            "other words in the same ink": zero + at(50, 500, "Withholding period: 63 days"),
            "white half off its banner": banner("0 G") + "1 g\n" + at(250, 500, "Withholding period: 0 days"),
        }.items():
            with self.subTest(name):
                got = self.quote(pdf(stream + "0 g\n" + at(50, 100, "Keep out of reach of children")))
                self.assertEqual(got["passages"], [])
                self.assertIn("may not be visible", got["unreadable_pages"][0]["why"])
        for name, stream in {
            "white on a black rule": banner("0 G") + "1 g\n" + zero,
            "black on a grey rule": banner(".7 G") + zero,
            "white on a red box": "1 0 0 rg " + box + "1 g\n" + zero,
            "bold by printing a little to the right": zero + at(50.3, 500, "Withholding period: 0 days"),
            "white with a drop shadow": "0 0 1 rg " + box + "0 g\n" + at(50.5, 499.5, "Withholding period: 0 days") + "1 g\n" + zero,
            "invisible words on top": zero + "q 0 0 1 1 re W n 1 g\n" + zero + "Q",
            "ruled table": zero + "0 G 1 w 40 496 m 300 496 l 40 512 m 300 512 l S\n",
        }.items():
            with self.subTest(name):
                got = self.quote(pdf(stream))
                self.assertEqual((got["result"], [p["quote"] for p in got["passages"]]), ("quoted from the label", [["Withholding period: 0 days"]]))

    def test_hidden_column_does_not_hide_its_neighbours(self):
        got = self.quote(pdf(at(50, 500, "Withholding period: 21 days") + "1 g\n" + at(350, 500, "Hidden footer")))
        self.assertEqual([p["quote"] for p in got["passages"]], [["Withholding period: 21 days | " + cli.COLUMN_GAP]])
        self.assertEqual(got["result"], "quoted from part of the label")
        # A match in the hidden column, or hidden letters inside the matching column, is still refused.
        for stream in (at(50, 500, "Hidden footer") + "1 g\n" + at(350, 500, "Withholding period: 0 days"),
                       at(50, 500, "Withholding period:") + "1 g\n" + at(140, 500, "0 days")):
            self.assertEqual(self.quote(pdf(stream))["passages"], [])

    def test_hidden_letters_cannot_break_up_a_visible_match(self):
        noise = "1 g " + at(53, 700, "xxxxxxxxxxxxxxxxxxxx") + "0 g "
        got = self.quote(pdf(at(50, 720, "WITHHOLDING PERIOD: 63 days") + "".join(at(50, 600 - 12 * i, "filler") for i in range(3)) + noise + self.SEVEN), count=1)
        self.assertEqual(got["result"], "quoted from part of the label")
        self.assertEqual([p["quote"] for p in got["passages"]], [["WITHHOLDING PERIOD: 63 days"]])

    def test_hidden_row_inside_a_passage_leaves_a_marked_gap(self):
        rows = at(50, 700, "WITHHOLDING PERIODS") + at(50, 688, "Meat: 7 days") + at(50, 676, "Milk: 35 days") + at(50, 664, "Eggs: 3 days") + "1 g 40 662 300 22 re f 0 g " + at(50, 652, "Wool: nil")
        got = self.quote(pdf(rows))
        self.assertEqual([p["quote"] for p in got["passages"]], [["WITHHOLDING PERIODS", "Meat: 7 days", cli.GAP, "Wool: nil"]])
        self.assertEqual((got["result"], len(got["unreadable_pages"])), ("quoted from part of the label", 1))
        self.assertIn("other periods may be missing", got["reason"])

    def test_approval_stamp_hides_only_what_it_covers(self):
        # A see-through picture, 2 by 1: clear on the left, solid on the right.
        stamp = b"\n9 0 obj <</Subtype/Image/Width 2/Height 1/SMask 8 0 R/Length 1>>\nstream\nx\nendstream endobj\n8 0 obj <</Subtype/Image/Width 2/Height 1/BitsPerComponent 8/Length 2>>\nstream\n\x00\xff\nendstream endobj"
        for left, quoted in ((40, [["WITHHOLDING PERIOD: 7 days"]]), (-260, [])):
            data = pdf(self.SEVEN + f"q 600 0 0 30 {left} 690 cm /X Do Q").replace(b"/Resources<<", b"/Resources<</XObject<</X 9 0 R>>") + stamp
            self.assertEqual([p["quote"] for p in self.quote(data)["passages"]], quoted)

    def test_layer_rules_that_are_not_followed_are_refused(self):
        text = "/OC /Old BDC " + self.SEVEN + " EMC " + self.SIXTY
        for rule in (b"/P/AllOn", b"/VE[/Not 5 0 R]"):
            data = pdf(text).replace(b"/Resources<<", b"/Resources<</Properties<</Old<</Type/OCMD/OCGs[5 0 R]" + rule + b">>>>")
            got = self.quote(data)
            self.assertEqual((got["result"], got["passages"]), ("not found on the label", []))
            self.assertIn("layers", got["unreadable_pages"][0]["why"])

    def test_text_under_a_comment_is_not_quoted(self):
        """Regression: words under a redaction or a strikeout were quoted, with only a warning."""
        plain = "".join(at(50, 600 - 12 * n, "Shake well before use and keep out of reach of children.") for n in range(6))
        over, away = b"/Rect[40 690 400 720]", b"/Rect[40 90 400 120]"
        for note, quoted in (
            (b"/Subtype/Redact" + over, False), (b"/Subtype/StrikeOut" + away + b"/QuadPoints[40 720 400 720 40 690 400 690]", False),
            (b"/Subtype/Screen/AP<</N 9 0 R>>" + over, False), (b"/Subtype/StrikeOut" + away, True), (b"/Subtype/Link" + over, True),
            (b"/Subtype/Popup" + over, True), (b"/Subtype/StrikeOut", False),
            (b"/Subtype/Widget/FT/Tx/V(Replacement)/MK<</BG[1 1 1]>>" + over, False), (b"/Subtype/Widget/FT/Tx" + away, True),
        ):
            with self.subTest(note):
                got = self.quote(pdf(self.SEVEN + plain).replace(b"/Type/Page/Parent", b"/Annots[<<" + note + b">>]/Type/Page/Parent"))
                self.assertEqual(bool(got["passages"]), quoted)
                if not quoted:
                    self.assertIn("comment or form field", " ".join(page["why"] for page in got["unreadable_pages"]))
        # The words that follow on the next page are checked too.
        data = pdf(at(50, 700, "WITHHOLDING PERIOD") + plain, at(50, 700, "Meat: 7 days"))
        head, _, tail = data.rpartition(b"/Type/Page/Parent")
        got = self.quote(head + b"/Annots[<</Subtype/Redact" + over + b">>]/Type/Page/Parent" + tail)
        self.assertNotIn("7 days", json.dumps(got["passages"]))

    def test_a_shading_covers_only_its_own_box(self):
        plain = "".join(at(50, 600 - 12 * n, "Shake well before use and keep out of reach of children.") for n in range(6))
        for box, order, quoted in ((b"[0 730 612 792]", "/Sh1 sh {}", True), (b"[0 730 612 792]", "{} /Sh1 sh", True), (b"[0 600 612 792]", "/Sh1 sh {}", False), (b"[0 600 612 792]", "{} /Sh1 sh", False)):
            with self.subTest(box=box, order=order):
                data = pdf(order.format(self.SEVEN + plain)).replace(b"/Resources<<", b"/Resources<</Shading<</Sh1<</ShadingType 2/BBox" + box + b">>>>")
                self.assertEqual(bool(self.quote(data)["passages"]), quoted)

    def test_a_stencil_covers_only_where_it_has_ink(self):
        """A clear part of a watermark, drawn over or under the words, does not hide them."""
        words = at(150, 700, "WITHHOLDING PERIOD: 7 days") + "".join(at(50, 600 - 12 * n, "Shake well before use and keep out of reach of children.") for n in range(6))
        for data, decode, quoted in ((b"\x7f", "", True), (b"\x80", "", False), (b"\x80", "/D[1 0]", True), (b"\x00", "", False), (b"\xef", "", False)):
            stencil = f"q 0 g 600 0 0 30 0 690 cm BI /W 8 /H 1 /IM true /BPC 1 {decode} ID {data.decode('latin1')} EI Q "
            for stream in (stencil + words, words + stencil):
                with self.subTest(data=data, decode=decode, first=stream[:1]):
                    self.assertEqual(bool(self.quote(pdf(stream))["passages"]), quoted)
        mask = b"\n9 0 obj <</Subtype/Image/Width 8/Height 1/ImageMask true/BitsPerComponent 1/Length 1>>\nstream\n%s\nendstream endobj"
        for data, quoted in ((b"\x7f", True), (b"\x00", False)):
            page = pdf(words + "q 0 g 600 0 0 30 0 690 cm /X Do Q").replace(b"/Resources<<", b"/Resources<</XObject<</X 9 0 R>>")
            self.assertEqual(bool(self.quote(page + mask % data)["passages"]), quoted)

    def test_not_a_pdf(self):
        with self.assertRaises(PdfError):
            read_pdf(b"hello")


class CommandTests(unittest.TestCase):
    def run_cli(self, *arguments: str) -> tuple:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main([*arguments, "--json"])
        return code, json.loads(out.getvalue())

    def fake(self, url, **kwargs):
        if kwargs.get("data"):
            return Page(b"No Results Found." if b"P999999" in kwargs["data"] else PRODUCT.encode(), NOW)
        return Page(LANDING.encode() if url == cli.REGISTER else pdf(at(50, 700, "WITHHOLDING PERIOD: 56 days")) if "70069" in url else CSV, NOW)

    def test_commands(self):
        products = cli.parse_register(CSV, COLUMN)
        with mock.patch.object(cli, "fetch", self.fake), mock.patch.object(cli, "remember"), \
                mock.patch.object(cli, "download", return_value=(products, NOW)):
            code, got = self.run_cli("search", "O", "--limit", "1")
            self.assertEqual((code, got["meta"]["total_matches"], got["meta"]["complete"]), (0, 3, False))
            code, got = self.run_cli("search", "unknown thing")
            self.assertEqual((code, got["results"]), (0, []))
            self.assertIn("does not show a product is unregistered", " ".join(got["meta"]["notes"]))
            self.assertEqual(self.run_cli("search", "a", "--type", "Nope")[0], 2)
            self.assertEqual(self.run_cli("ingredient", "nosuch")[0], 2)
            self.assertEqual(self.run_cli("ingredient", "doramectin")[1]["meta"]["total_matches"], 1)
            self.assertEqual(self.run_cli("product", "P999999")[0], 2)
            self.assertEqual(self.run_cli("product", "banana")[0], 2)
            code, got = self.run_cli("label", "p7250")
            self.assertEqual(got["results"][0]["passages"][0]["quote"], ["WITHHOLDING PERIOD: 56 days"])
            self.assertIn("never means there is no withholding period", " ".join(got["meta"]["notes"]))
            self.assertEqual([got["meta"][k] for k in ("labels_listed", "labels_attempted", "labels_read", "complete")], [1, 1, 1, True])
            code, got = self.run_cli("label", "p7250", "--find", "no such words")
            self.assertEqual((code, got["meta"]["complete"]), (0, True))

    def test_unread_labels_are_not_called_complete(self):
        page = at(50, 700, "WITHHOLDING PERIOD: 56 days")

        def label(*bodies: bytes) -> tuple:
            """Give the product one label link for each body."""
            link = next(a for a in cli.re.findall(r"<a\s[^>]*>.*?</a>", PRODUCT, cli.re.S) if "70069" in a)
            product = PRODUCT.replace(link, "".join(link.replace("70069", f"70069{i}") for i in range(len(bodies))))

            def fetch(url, **kwargs):
                if kwargs.get("data"):
                    return Page(product.encode(), NOW)
                found = cli.re.search(r"70069(\d)", url)
                return Page(bodies[int(found[1])], NOW) if found else self.fake(url)
            with mock.patch.object(cli, "fetch", fetch), mock.patch.object(cli, "remember"):
                return self.run_cli("label", "p7250")

        error = b"<html>service temporarily unavailable</html>"
        for body in (error, pdf("q Q")):
            code, got = label(body)
            self.assertEqual((code, got["error"]["type"]), (6, "schema_failure"))
            self.assertIn("does not mean there is no withholding period", got["error"]["message"])
        code, got = label(pdf(page), error)
        self.assertEqual((code, got["meta"]["labels_attempted"], got["meta"]["labels_read"], got["meta"]["complete"]), (0, 2, 1, False))
        full = page + "".join(at(50, 600 - 12 * i, "Keep out of reach of children and animals") for i in range(8))
        code, got = label(pdf(full + "q 300 0 0 100 50 300 cm BI /W 1 /H 1 ID x EI Q "))
        self.assertEqual((code, got["results"][0]["unreadable_pages"], got["meta"]["complete"]), (0, [], False))
        self.assertTrue(label(pdf(full))[1]["meta"]["complete"])
        code, got = label(pdf(page, "q Q"))
        self.assertEqual((code, got["meta"]["labels_read"], got["meta"]["complete"]), (0, 1, False))

    def test_light_text_requires_a_confirmed_background(self):
        rule = "0 G 30 w 40 501 m 300 501 l S\n"
        fill = "0 g 40 490 260 30 re f\n"
        warning = "Withholding period: 0 days"
        instructions = "Keep out of reach of children"
        text = "1 g\n" + at(50, 500, warning) + "0 g\n" + at(50, 100, instructions)
        for name, background, settings, complete in (
            ("dash gap", "[1 500] 0 d " + rule, b"", False),
            ("dash gap from graphics state", "/G gs " + rule, b"/D [[1 500] 0]", False),
            ("transparent fill", f"q /G gs {fill} Q", b"/ca .01", False),
            ("transparent stroke", f"q /G gs {rule} Q", b"/CA .01", False),
            ("masked fill", f"q /G gs {fill} Q", b"/SMask <</S /Alpha>>", False),
            ("unknown fill opacity", f"q /G gs {fill} Q", b"/ca 5 0 R", False),
            ("solid stroke", rule, b"", True),
            ("dash reset and independent stroke alpha", "/G gs [] 0 d " + rule + " /Opaque gs ", b"/D [[1 500] 0] /ca .01", True),
            ("opaque fill", fill, b"", True),
        ):
            with self.subTest(name):
                data = pdf(background + "\n" + text).replace(b"/Resources<<", b"/Resources<</ExtGState<</Opaque <</ca 1>> /G <<" + settings + b">>>>")

                def fetch(url, **kwargs):
                    return Page(data, NOW) if "70069" in url else self.fake(url, **kwargs)

                with mock.patch.object(cli, "fetch", fetch), mock.patch.object(cli, "remember"):
                    code, got = self.run_cli("label", "p7250")
                self.assertEqual(code, 0)
                self.assertIs(got["meta"]["complete"], complete)
                label = got["results"][0]
                self.assertEqual([p["quote"] for p in label["passages"]], [[warning, instructions]] if complete else [])
                if not complete:
                    self.assertIn("may not be visible", label["unreadable_pages"][0]["why"])

    def test_small_register_is_treated_as_incomplete(self):
        with mock.patch.object(cli, "fetch", self.fake), mock.patch.object(cli, "remember") as saved:
            code, got = self.run_cli("search", "dectomax")
        self.assertEqual((code, got["error"]["type"]), (6, "schema_failure"))
        saved.assert_not_called()

    def test_blocked_and_down_are_errors(self):
        for raised, code in ((source.nzfetch.RateLimited("slow", retry_after="60"), 4), (source.nzfetch.Blocked("wall"), 4), (source.nzfetch.FetchError("down"), 5)):
            with mock.patch.object(source.nzfetch, "fetch_bytes", side_effect=raised):
                got = self.run_cli("search", "x")
            self.assertEqual((got[0], got[1]["results"]), (code, []))
            self.assertIn("network error", got[1]["error"]["message"])


def passed() -> bool:
    suite = unittest.defaultTestLoader.loadTestsFromName(__name__)
    out = io.StringIO()
    result = unittest.TextTestRunner(stream=out).run(suite)
    if not result.wasSuccessful():
        import sys
        print(out.getvalue(), file=sys.stderr)
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    unittest.main()
