#!/usr/bin/env python3
"""Cumulative feed-sniffing regression table from every review round, plus real captured feeds.

Each row is (name, body, feed format, expected titles or the expected error string).
Run directly; exits non-zero on any failing row.
"""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / 'tests' / 'fixtures'
NON_FEED = 'unexpected non-feed response'
TRUNCATED = 'truncated or malformed feed'
CHANNEL = ('<channel><item><title>Headline</title>'
           '<link>https://example.invalid/story</link></item></channel>')
RSS = f'<rss version="2.0">{CHANNEL}</rss>'
DECL = '<?xml version="1.0" encoding="UTF-8"?>'
ATOM = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Headline</title>'
        '<link rel="alternate" href="https://example.invalid/story"/></entry></feed>')
RDF = ('<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/">'
       '<channel><title>C</title></channel><item><title>Headline</title>'
       '<link>https://example.invalid/story</link></item></rdf:RDF>')


def real(name):
    return (FIXTURES / name).read_text(encoding='utf-8')


RNZ_TITLES = [
    'Tech problems stop NZQA from using new $7m database',
    "'Your rights will suffer': Bainimarama urges Fijians to respect chiefs but keep them out of politics",
    "'Bad day': Fire crews battle large forest fire as high temperatures loom",
]
HERALD_TITLES = [
    'Firefighters called to blaze in roof space at Auckland University of Technology, bus routes impacted',
    'No more car registration windscreen labels needed from March',
]
NEWSROOM_TITLES = ['A Sitting Duck Government', 'Best illustrated book of 2026: Jane Ussher']
SPINOFF_TITLES = [
    'The cost of being: An engineer with nearly a million dollars in annual income',
    'Gaps on shelves, spreadsheets and paper records: Woolworths’ cyber disruption continues',
]

ROWS = [
    # round 1 (#348 6122c70): HTML error pages carrying RSS-looking fragments are not feeds
    ('r1 HTML error page with RSS fragment',
     '<html><body><p>Upstream error mentioning <rss version="2.0"><channel></channel></rss></p></body></html>', 'rss', NON_FEED),
    ('r1 HTML page wrapping a full RSS document', f'<html><body>{RSS}</body></html>', 'rss', NON_FEED),
    ('r1 HTML doctype page with rss element', '<!DOCTYPE html><html><head><title>Error</title></head><body><rss><channel/></rss></body></html>', 'rss', NON_FEED),
    ('r1 commented rss before HTML', '<!-- <rss> --><html><body>Error page</body></html>', 'rss', NON_FEED),
    ('r1 maintenance page', '<html><body>Maintenance</body></html>', 'rss', NON_FEED),
    # recheck 1 (#348 9ea4ec2): DOCTYPE prologs
    ('rc1 simple DOCTYPE', '<!DOCTYPE rss>' + RSS, 'rss', ['Headline']),
    # recheck 2 (#348 b515f13): richer prologs
    ('rc2 declaration, comment and external DTD',
     '<?xml version="1.0"?><!-- fixture --><!DOCTYPE rss SYSTEM "https://example.invalid/rss.dtd">' + RSS, 'rss', ['Headline']),
    ('rc2 public DTD with internal subset',
     DECL + '\n<!DOCTYPE rss PUBLIC "-//Netscape Communications//DTD RSS 0.91//EN" "https://example.invalid/rss.dtd" [<!ENTITY gt ">">]>\n<!-- c -->\n' + RSS,
     'rss', ['Headline']),
    ('rc2 DTD subset comment with ]', '<!DOCTYPE rss [<!-- ] -->]>' + RSS, 'rss', ['Headline']),
    ('rc2 DTD subset PI with ]>', '<!DOCTYPE rss [<?fixture sample ]> text?>]>' + RSS, 'rss', ['Headline']),
    # fixer notes (ab21913)
    ('fix prefixed RDF root', f'<r:RDF xmlns:r="http://www.w3.org/1999/02/22-rdf-syntax-ns#">{CHANNEL}</r:RDF>', 'rss', ['Headline']),
    ('fix empty RSS feed is healthy', DECL + '<rss version="2.0"><channel><title>Empty</title></channel></rss>', 'rss', []),
    ('fix empty Atom feed after BOM, stylesheet and comment',
     '﻿<?xml version="1.0"?><?xml-stylesheet type="text/xsl" href="/rss.xsl"?><!-- c --><feed xmlns="http://www.w3.org/2005/Atom"><title>Empty</title></feed>',
     'atom', []),
    # recheck 3 (#348 ab21913)
    ('rc3 leading newline before XML declaration', '\n' + DECL + RSS, 'rss', ['Headline']),
    ('rc3 BOM and stylesheet PI', '﻿<?xml-stylesheet href="/rss.xsl"?><!DOCTYPE rss>' + RSS, 'rss', ['Headline']),
    ('rc3 ISO-8859-1 declaration', '<?xml version="1.0" encoding="ISO-8859-1"?>' + RSS, 'rss', ['Headline']),
    ('rc3 windows-1252 declaration', '<?xml version="1.0" encoding="windows-1252"?>' + RSS, 'rss', ['Headline']),
    ('rc3 &nbsp; in item title',
     '<rss><channel><item><title>Head&nbsp;line</title><link>https://example.invalid/story</link></item></channel></rss>',
     'rss', ['Head\xa0line']),
    ('rc3 HTML root wrapping rss, empty body', f'<html>{RSS}<body></body></html>', 'rss', NON_FEED),
    ('rc3 XHTML root wrapping rss', f'<html xmlns="http://www.w3.org/1999/xhtml">{RSS}</html>', 'rss', NON_FEED),
    ('rc3 Atom default namespace', DECL + ATOM, 'atom', ['Headline']),
    ('rc3 RDF RSS 1.0', DECL + RDF, 'rss', ['Headline']),
    # this round: leading whitespace/BOM neighbours
    ('leading CRLF and tabs before declaration', '\r\n\t ' + DECL + RSS, 'rss', ['Headline']),
    ('BOM then newline before declaration', '﻿\n' + DECL + RSS, 'rss', ['Headline']),
    ('newline then BOM before declaration', '\n﻿' + DECL + RSS, 'rss', ['Headline']),
    ('leading blank lines before Atom', '\n\n' + DECL + ATOM, 'atom', ['Headline']),
    ('leading newline before DOCTYPE without declaration', '\n<!DOCTYPE rss>' + RSS, 'rss', ['Headline']),
    ('leading newline before HTML error page', '\n\n<html><body>' + RSS + '</body></html>', 'rss', NON_FEED),
    ('leading newline then PHP warning text', '\nWarning: something failed\n' + DECL + RSS, 'rss', NON_FEED),
    ('empty body', '', 'rss', NON_FEED),
    ('whitespace and BOM only', '﻿ \n', 'rss', NON_FEED),
    # real captured feeds (2026-12-14)
    ('real RNZ news RSS', real('real-rnz-news.xml'), 'rss', RNZ_TITLES),
    ('real NZ Herald Arc RSS', real('real-nzherald-nz.xml'), 'rss', HERALD_TITLES),
    ('real Newsroom WordPress RSS', real('real-newsroom-wordpress.xml'), 'rss', NEWSROOM_TITLES),
    ('real Spinoff Atom', real('real-spinoff-atom.xml'), 'atom', SPINOFF_TITLES),
    ('real Newsroom with WordPress leading newline', '\n\n' + real('real-newsroom-wordpress.xml'), 'rss', NEWSROOM_TITLES),
    ('real RNZ with BOM and leading newline', '﻿\n' + real('real-rnz-news.xml'), 'rss', RNZ_TITLES),
    ('real Spinoff with leading spaces', '   \n' + real('real-spinoff-atom.xml'), 'atom', SPINOFF_TITLES),
    # recheck 4 fresh probes (#348 53f00ec)
    ('rc4 BOM, space and tab before declaration, CDATA title with macron and ampersand',
     '\ufeff \t' + DECL + '<rss version="2.0"><channel><title>News</title><item>'
     '<title><![CDATA[Flood recovery: Whānau & volunteers]]></title><link>https://www.rnz.co.nz/story/1</link>'
     '</item></channel></rss>', 'rss', ['Flood recovery: Whānau & volunteers']),
    ('rc4 HTTP 200 maintenance page with full RSS in an HTML template',
     '<!DOCTYPE html><html><head><title>Down for maintenance</title></head><body><main><h1>Maintenance</h1>'
     '<pre>' + DECL + RSS + '</pre></main></body></html>', 'rss', NON_FEED),
    ('rc4 Atom source with BOM, whitespace, stylesheet PI and alternate link',
     '\ufeff \n' + DECL + '<?xml-stylesheet type="text/xsl" href="/atom.xsl"?>'
     '<feed xmlns="http://www.w3.org/2005/Atom"><title>F</title><entry><title>Budget update</title>'
     '<link rel="self" href="https://example.invalid/self"/><link rel="alternate" href="https://example.invalid/budget"/>'
     '</entry></feed>', 'atom', ['Budget update']),
    ('rc4 RSS-configured source switches to valid Atom', DECL + ATOM, 'rss', ['Headline']),
    ('rc4 BOM and CRLF before declaration, cut before the first closing item',
     '\ufeff \r\n' + DECL + '\r\n<rss version="2.0"><channel><title>News</title><link>https://www.rnz.co.nz/</link>'
     '<description>News</description><item><title><![CDATA[Flood recovery: Whānau & volunteers]]></title>'
     '<link>https://www.rnz.co.nz/story/1</link>', 'rss', TRUNCATED),
    # this round: neighbours of the completeness and root-kind fixes
    ('truncated after one complete item', DECL + '<rss version="2.0"><channel>'
     '<item><title>Headline</title><link>https://example.invalid/story</link></item>'
     '<item><title>Second</title>', 'rss', TRUNCATED),
    ('items closed but root never closes', DECL + '<rss version="2.0">' + CHANNEL, 'rss', TRUNCATED),
    ('truncated Atom mid-entry', DECL + '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Headline</title>',
     'atom', TRUNCATED),
    ('cut inside a CDATA section', DECL + '<rss><channel><item><title><![CDATA[Head', 'rss', TRUNCATED),
    ('declaration then truncated empty channel', DECL + '<rss><channel><title>Empty</title>', 'rss', TRUNCATED),
    ('Atom-configured source switches to RSS', DECL + RSS, 'atom', ['Headline']),
    ('complete feed with a bare ampersand still reads',
     '<rss><channel><item><title>Q&A Headline</title><link>https://example.invalid/story</link></item></channel></rss>',
     'rss', ['Q&A Headline']),
    ('bare ampersand and then truncated',
     '<rss><channel><item><title>Q&A Headline</title><link>https://example.invalid/story</link>', 'rss', TRUNCATED),
    ('trailing comment and whitespace after the root', DECL + RSS + '\n<!-- cached 2026-12-14 -->\n', 'rss', ['Headline']),
]


class FeedRegressionTable(unittest.TestCase):
    def test_rows(self):
        for name, body, fmt, expected in ROWS:
            feed = {'id': 'fixture', 'name': 'Fixture', 'url': 'https://example.invalid/rss', 'format': fmt}
            with self.subTest(row=name), patch.object(cli.nzfetch, 'fetch_text', return_value=body):
                result = cli.fetch_feed(feed)
                if isinstance(expected, str):
                    self.assertEqual((result['ok'], result['error'], result['items']), (False, expected, []))
                else:
                    self.assertEqual(result['error'], None)
                    self.assertTrue(result['ok'])
                    self.assertEqual([item['title'] for item in result['items']], expected)

    def test_real_feed_fields(self):
        feed = {'id': 'rnz', 'name': 'RNZ', 'url': 'https://example.invalid/rss', 'format': 'rss'}
        with patch.object(cli.nzfetch, 'fetch_text', return_value=real('real-rnz-news.xml')):
            item = cli.fetch_feed(feed)['items'][0]
        self.assertEqual(item['url'], 'https://www.rnz.co.nz/news/education/3213288/tech-problems-stop-nzqa-from-using-new-7m-database')
        self.assertEqual(item['published'].isoformat(), '2026-12-15T09:15:27+13:00')
        self.assertEqual(item['summary'], 'When the agency turned on the new system in September, it found problems.')
        feed = {'id': 'spinoff', 'name': 'The Spinoff', 'url': 'https://example.invalid/rss', 'format': 'atom'}
        with patch.object(cli.nzfetch, 'fetch_text', return_value=real('real-spinoff-atom.xml')):
            item = cli.fetch_feed(feed)['items'][0]
        self.assertTrue(item['url'].startswith('https://thespinoff.co.nz/society/15-12-2026/the-cost-of-being'))


MAINTENANCE = '<!DOCTYPE html><html><body><h1>Back soon</h1><pre>' + RSS + '</pre></body></html>'
CUT = DECL + '<rss version="2.0"><channel><item><title>Headline</title><link>https://example.invalid/story</link>'
# (name, fetch outcome, argv, expected exit). 6 schema, 5 transport, 4 blocked.
EXIT_ROWS = [
    ('rc4 source rnz plain HTTP 200 maintenance page', MAINTENANCE, ['source', 'rnz', '--json'], 6),
    ('rc4 source rnz truncated RSS', CUT, ['source', 'rnz', '--json'], 6),
    ('rc4 source rnz transport error', 'fetch_error', ['source', 'rnz', '--json'], 5),
    ('rc4 source rnz blocked fetch', 'blocked', ['source', 'rnz', '--json'], 4),
    ('headlines with every feed truncated', CUT, ['headlines', '--json'], 6),
    ('source rnz healthy feed', DECL + RSS, ['source', 'rnz', '--json'], 0),
]


class ExitCodeRegressionTable(unittest.TestCase):
    def test_rows(self):
        def outcome(body):
            def fake_fetch(url, **_kw):
                if body == 'fetch_error':
                    raise cli.nzfetch.FetchError(f'{url} unavailable after 1 attempt(s) (timed out)')
                if body == 'blocked':
                    raise cli.nzfetch.Blocked(f'{url} blocked after 1 attempt(s) (HTTP 403)')
                return body
            return fake_fetch

        for name, body, argv, expected in EXIT_ROWS:
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(row=name):
                with patch.object(cli.nzfetch, 'fetch_text', side_effect=outcome(body)), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        code = cli.main(argv)
                    except SystemExit as exc:
                        code = exc.code
                self.assertEqual(code, expected, err.getvalue())
                self.assertNotIn('Traceback', err.getvalue())
                if code == 0:
                    json.loads(out.getvalue(), parse_constant=lambda token: self.fail(f'non-finite JSON {token}'))


if __name__ == '__main__':
    suite = unittest.TestSuite()
    for case in (FeedRegressionTable, ExitCodeRegressionTable):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
