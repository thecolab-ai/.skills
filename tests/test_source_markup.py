"""Exercise the shared source projection without network or browser state."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from source_markup import page_generated_comment, streamed_panel, unstruck_prices, visible_html


class SourceMarkupTest(unittest.TestCase):
    def test_inert_elements(self):
        source = ("<main><p>First</p><!-- <p>Comment</p> -->"
                  "<template><template><p>Nested</p></template><p>Still inert</p></template>"
                  "<div data-attr='>' hidden='false'><div>Nested</div><p>Hidden</p></div>"
                  "<SCRIPT>const item = '<p>Script</p>';</SCRIPT>"
                  "<p STYLE='visibility : collapse !important'>Collapsed</p><p>Last</p></main>")
        self.assertEqual(visible_html(source), "<main><p>First</p><p>Last</p></main>")

    def test_unclosed_and_nested_inert_content(self):
        for inert in ("<!-- <p>Not visible</p>", "<template/> <p>Not visible</p>",
                      "<section hidden></main><p>Not visible</p>", "<script><p>Not visible</p>"):
            with self.subTest(inert=inert):
                self.assertEqual(visible_html("<main><p>Visible</p>" + inert), "<main><p>Visible</p>")

    def test_script_data_is_not_markup(self):
        source = ('<script type="application/json">{"description":"<article>sample</article>"}</script>'
                  '<template><script>{"hidden":true}</script></template>')
        self.assertEqual(visible_html(source), "")
        self.assertEqual(visible_html(source, keep_scripts=True),
                         r'<script type="application/json">{"description":"\u003carticle>sample\u003c/article>"}</script>')

    def test_selected_cms_metadata(self):
        source = ('<!-- Product text <tr>fake row</tr> -->'
                  '<!-- Squiz banner\n  Page generated: 29 December 2026 14:17:30\n-->')
        self.assertEqual(visible_html(source, markers={"comment": page_generated_comment}),
                         "<!-- Page generated: 29 December 2026 14:17:30\n-->")

    def test_price_decoration_follows_ancestors(self):
        source = ('<main><article id="one"><p class="prices"><span data-state="retired today">$7</span>'
                  '<span>$8</span></p><div style="TEXT-DECORATION: underline line-through">'
                  '<span>&#36;9.99</span></div></article></main>'
                  '<style>aside, #one .prices > span[data-state~="retired"] '
                  '{ text-decoration-line: line-through !important; }</style>')
        self.assertEqual(visible_html(source, prices=True),
                         '<main><article id="one"><p class="prices"><span data-state="retired today"><s>$7</s></span>'
                         '<span>$8</span></p><div style="TEXT-DECORATION: underline line-through">'
                         '<span><s>&#36;</s><s>9.99</s></span></div></article></main>')
        with self.assertRaisesRegex(ValueError, "Crossed-out price"):
            unstruck_prices(visible_html(source, prices=True))
        self.assertEqual(unstruck_prices('<span>$8</span>'), '<span>$8</span>')

    def test_comment_and_template_styles_do_not_apply(self):
        source = ('<!--<style>span{text-decoration:line-through}</style>-->'
                  '<template><style>span{text-decoration:line-through}</style><span>$1</span></template>'
                  '<span>$2</span>')
        self.assertEqual(visible_html(source, prices=True), "<span>$2</span>")

    def test_only_a_committed_streaming_panel_is_visible(self):
        boundary = '<template id="B:0"></template>'
        panel = '<div hidden id="S:0"><p>Published</p><p hidden>Still hidden</p></div>'
        instruction = '<script>$RC("B:0","S:0")</script>'
        source = boundary + panel + instruction
        self.assertIn("Published", visible_html(source, retain_hidden=streamed_panel(source)))
        self.assertNotIn("Still hidden", visible_html(source, retain_hidden=streamed_panel(source)))
        for invalid in (panel + instruction, boundary + panel, boundary + panel + "<!--" + instruction + "-->",
                        boundary + panel + instruction.replace("<script>", '<script type="application/json">')):
            with self.subTest(invalid=invalid):
                self.assertIsNone(streamed_panel(invalid))
                self.assertNotIn("Published", visible_html(invalid, retain_hidden=streamed_panel(invalid)))
