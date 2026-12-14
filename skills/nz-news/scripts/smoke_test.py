#!/usr/bin/env python3
"""Deterministic news/interview fixtures, then two bounded public feed probes."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import cli
from test_interviews import InterviewTests
from test_search import SearchMatcherTests
from test_regressions import FeedRegressionTable

SKILL_DIR = Path(__file__).resolve().parents[1]
CLI = SKILL_DIR / 'scripts/cli.py'


class NewsFixtures(unittest.TestCase):
    def test_rss_and_search_fixture(self):
        feed = {'id':'synthetic', 'name':'Synthetic News'}
        xml = '''<rss><channel><item><title><![CDATA[<b>Synthetic cyclone headline</b>]]></title>
        <link>https://www.rnz.co.nz/news/1</link><pubDate>Sun, 19 Jul 2026 09:30:00 +1200</pubDate>
        <description><![CDATA[<p>Synthetic summary.</p>]]></description></item></channel></rss>'''
        rows = cli.parse_rss_items(xml, feed)
        self.assertEqual(rows[0]['title'], 'Synthetic cyclone headline')
        self.assertEqual(rows[0]['sourceId'], 'synthetic')
        self.assertEqual(rows[0]['published'].isoformat(), '2026-07-19T09:30:00+12:00')
        self.assertEqual(len(cli.apply_search_filters(rows, keyword='cyclone')), 1)
        self.assertEqual(cli.apply_search_filters(rows, keyword='unmatched-928374'), [])

    def test_gmt_date_and_undated_items_kept_without_since(self):
        feed = {'id': 'synthetic', 'name': 'Synthetic News'}
        xml = '''<rss><channel>
        <item xml:lang="en"><title>Budget &amp;lt;2026&amp;gt; &mdash; PM&#8217;s speech</title>
        <link>https://www.rnz.co.nz/news/2</link><pubDate>Mon, 14 Dec 2026 08:00:00 GMT</pubDate>
        <description>Rates &amp; housing &rsquo;update&rsquo;.</description></item>
        <item><title>Undated cyclone alert</title>
        <link>https://www.rnz.co.nz/news/3</link><description>Missing pubDate.</description></item>
        </channel></rss>'''
        rows = cli.parse_rss_items(xml, feed)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['published'].isoformat(), '2026-12-14T08:00:00+00:00')
        self.assertEqual(rows[0]['title'], 'Budget &lt;2026&gt; — PM’s speech')
        self.assertIn('’update’', rows[0]['summary'])
        # Without --since-hours/--since-date, undated items must not be dropped by search
        self.assertEqual(len(cli.apply_search_filters(rows, keyword='cyclone')), 1)
        # With an explicit --since-hours window, undated items are excluded
        self.assertEqual(cli.apply_search_filters(rows, keyword='cyclone', since_hours=24), [])

    def test_atom_alternate_link_and_attributes(self):
        feed = {'id': 'spinoff', 'name': 'The Spinoff', 'format': 'atom'}
        xml = '''<feed xmlns="http://www.w3.org/2005/Atom">
        <entry xml:lang="en">
          <title>Atom &ndash; test</title>
          <link rel="enclosure" href="https://example.invalid/audio.mp3"/>
          <link rel="alternate" href='https://thespinoff.co.nz/story/1'/>
          <published>2026-12-14T06:00:00Z</published>
          <summary>Story summary.</summary>
        </entry></feed>'''
        rows = cli.parse_atom_items(xml, feed)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['url'], 'https://thespinoff.co.nz/story/1')
        self.assertEqual(rows[0]['title'], 'Atom – test')

    def test_fail_closed_when_all_feeds_fail_or_return_html(self):
        import contextlib
        import io
        feed = {'id': 'synthetic', 'name': 'Synthetic', 'url': 'https://example.invalid/rss', 'format': 'rss'}
        for html_body in (
            '<html><body>Maintenance</body></html>',
            '<!DOCTYPE html><html><head><title>Error</title></head><body><rss><channel/></rss></body></html>',
            '<html><body><p>Upstream error mentioning <rss version="2.0"><channel></channel></rss></p></body></html>',
            '<!-- <rss> --><html><body>Error page</body></html>',
            '<html><body><rss><channel><item><title>Fake</title><link>https://example.invalid/1</link></item></channel></rss></body></html>',
        ):
            with self.subTest(html_body=html_body[:40]), patch.object(cli.nzfetch, 'fetch_text', return_value=html_body):
                res = cli.fetch_feed(feed)
            self.assertFalse(res['ok'])
            self.assertIsNotNone(res['error'])
            self.assertEqual(res['items'], [])

        # Legitimate empty XML feeds (with XML declaration, stylesheet PI, or comments) remain healthy.
        for empty_feed_xml in (
            '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Empty</title></channel></rss>',
            '\ufeff<?xml version="1.0"?><?xml-stylesheet type="text/xsl" href="/rss.xsl"?><!-- comment --><feed xmlns="http://www.w3.org/2005/Atom"><title>Empty</title></feed>',
        ):
            with self.subTest(empty_feed_xml=empty_feed_xml[:40]), patch.object(cli.nzfetch, 'fetch_text', return_value=empty_feed_xml):
                res = cli.fetch_feed(feed)
            self.assertTrue(res['ok'])
            self.assertIsNone(res['error'])
            self.assertEqual(res['items'], [])

        # Valid RSS documents with <!DOCTYPE rss> prologs (including internal subsets) are accepted.
        for doctype_rss in (
            '<!DOCTYPE rss><rss version="2.0"><channel><item><title>Headline</title><link>https://example.invalid/story</link></item></channel></rss>',
            '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE rss PUBLIC "-//Netscape Communications//DTD RSS 0.91//EN" "https://example.invalid/rss.dtd" [<!ENTITY gt ">">]>\n<!-- comment -->\n<rss version="0.91"><channel><item><title>Headline</title><link>https://example.invalid/story</link></item></channel></rss>',
        ):
            with self.subTest(doctype_rss=doctype_rss[:40]), patch.object(cli.nzfetch, 'fetch_text', return_value=doctype_rss):
                res = cli.fetch_feed(feed)
            self.assertTrue(res['ok'])
            self.assertIsNone(res['error'])
            self.assertEqual(len(res['items']), 1)
            self.assertEqual(res['items'][0]['title'], 'Headline')

        failed = [{'feed': feed, 'items': [], 'ok': False, 'error': 'HTTP 503', 'durationMs': 1}]
        with patch.object(cli, 'fetch_feeds', return_value=failed), contextlib.redirect_stderr(io.StringIO()):
            for fn, ns in (
                (cli.cmd_headlines, cli.argparse.Namespace(limit=5, json=True)),
                (cli.cmd_summary, cli.argparse.Namespace(json=True)),
                (cli.cmd_search, cli.argparse.Namespace(keyword_parts=['cyclone'], keyword=None, source=None, limit=5, json=True, exact=False, contains_all=False, substring=False, since_hours=None, since_date=None, exclude=None)),
            ):
                with self.subTest(fn=fn.__name__), self.assertRaises(SystemExit) as cm:
                    fn(ns)
                self.assertEqual(cm.exception.code, 5)

    def test_feed_root_prologs(self):
        feed = {'id': 'synthetic', 'name': 'Synthetic', 'url': 'https://example.invalid/rss'}
        channel = ('<channel><item><title>Headline</title>'
                   '<link>https://example.invalid/story</link></item></channel>')
        rss = f'<rss>{channel}</rss>'
        for name, body, titles, error in (
            ('HTML with RSS fragment', f'<html><body>{rss}</body></html>', [], 'unexpected non-feed response'),
            ('simple DOCTYPE', '<!DOCTYPE rss>' + rss, ['Headline'], None),
            ('declaration, comment and external DTD',
             '<?xml version="1.0"?><!-- fixture --><!DOCTYPE rss SYSTEM "https://example.invalid/rss.dtd">' + rss,
             ['Headline'], None),
            ('DTD comment with bracket', '<!DOCTYPE rss [<!-- ] -->]>' + rss, ['Headline'], None),
            ('DTD processing instruction with terminator', '<!DOCTYPE rss [<?fixture sample ]> text?>]>' + rss,
             ['Headline'], None),
            ('prefixed RDF root', f'<r:RDF xmlns:r="http://www.w3.org/1999/02/22-rdf-syntax-ns#">{channel}</r:RDF>',
             ['Headline'], None),
            ('BOM and stylesheet PI before DOCTYPE',
             '\ufeff<?xml-stylesheet href="/rss.xsl"?><!DOCTYPE rss>' + rss, ['Headline'], None),
        ):
            with self.subTest(case=name), patch.object(cli.nzfetch, 'fetch_text', return_value=body):
                result = cli.fetch_feed(feed)
                self.assertEqual(result['error'], error)
                self.assertEqual(result['ok'], error is None)
                self.assertEqual([item['title'] for item in result['items']], titles)

    def test_legacy_command_dispatch(self):
        for name, argv in (('cmd_summary',['summary','--json']), ('cmd_headlines',['headlines','--limit','2','--json']), ('cmd_search',['search','cyclone','--json'])):
            with self.subTest(command=name), patch.object(cli, name) as fn:
                fn.return_value = None
                self.assertEqual(cli.main(argv), 0)
                fn.assert_called_once()


def main():
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(NewsFixtures), unittest.defaultTestLoader.loadTestsFromTestCase(InterviewTests), unittest.defaultTestLoader.loadTestsFromTestCase(SearchMatcherTests), unittest.defaultTestLoader.loadTestsFromTestCase(FeedRegressionTable)])
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        return 1
    print(f'[PASS] fixture suite: {result.testsRun} news/interview/search tests')
    run = subprocess.run([sys.executable, str(CLI), '--help'], capture_output=True, timeout=10)
    assert run.returncode == 0 and b'interviews' in run.stdout
    for extra in ([], ['--contains', 'zz-no-interview-match-928374']):
        try:
            run = subprocess.run([sys.executable, str(CLI), 'interviews', '--programme', 'mike-hosking', '--limit', '2', '--json', *extra], capture_output=True, text=True, timeout=35)
        except subprocess.TimeoutExpired:
            print('[SKIP] live episode probe exceeded process deadline')
            return 0
        payload = json.loads(run.stdout)
        if run.returncode in {4, 5}:
            assert not payload['ok'] and payload['status'] in {'blocked','unavailable'}
            print(f"[SKIP] live episode source {payload['status']}")
            return 0
        assert run.returncode == 0, payload.get('error')
        assert payload['ok'] and payload['source_ledger']
        if extra:
            assert payload['status'] == 'empty' and payload['data'] == []
            print('[PASS] live no-match JSON is explicitly empty within scanned coverage')
        else:
            assert payload['data'] and payload['status'] == 'ok'
            assert payload['query']['window'] == 'last90days'
            assert all(row['provenance']['guid'] and row['provenance']['publication_date_raw'] for row in payload['data'])
            assert all(payload['query']['since'] <= row['publication_date'].replace('Z','+00:00') <= payload['query']['as_of'] for row in payload['data'])
            print('[PASS] live episode metadata, date window and provenance')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
