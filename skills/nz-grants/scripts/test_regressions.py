#!/usr/bin/env python3
"""Cumulative CommunityMatters fund-link regression table from every review round.

Each row is (name, page HTML, expected fund slugs); [] means the command must fail
closed with UpstreamUnavailable ("no CommunityMatters fund links found").
The live funds page sits behind a Cloudflare challenge for plain clients, so the
page-shaped rows are synthetic, modelled on a typical government site layout.
"""
import argparse
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

CLI = Path(__file__).resolve().parent / "cli.py"


def load_cli():
    spec = importlib.util.spec_from_file_location("nz_grants_cli_regressions", CLI)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def card(slug, title):
    return f'<article class="card"><header><h3><a href="/{slug}">{title}</a></h3></header><p>Summary.</p></article>'


SITE_HEADER = (
    '<header class="site-header" role="banner"><a href="/">Community Matters</a>'
    '<nav class="mega-menu"><ul><li><a href="/crown-funds">Crown funds</a>'
    '<ul><li><a href="/lottery-grants-board">Lottery Grants Board</a></li></ul></li>'
    '<li><a href="/funding-news">Funding news</a></li></ul></nav></header>'
)
SITE_FOOTER = (
    '<footer class="site-footer"><a href="/sitemap">Sitemap</a><a href="/funding-news">Funding news</a>'
    '<a href="/footer-fund">Footer Fund</a></footer>'
)

ROWS = [
    # round 1 (#338 7e39cfd)
    ("r1 Funding news anchor only", '<a href="/funding-news">Funding news</a>', []),
    ("r1 Funding news navigation", '<nav><a href="https://www.communitymatters.govt.nz/funding-news">Funding news</a></nav>', []),
    # recheck 1 (#338 51f9305)
    ("rc1 Community Events Fund", '<a href="/community-events-fund">Community Events Fund</a>', ["community-events-fund"]),
    # recheck 2 (#338 f13d573)
    ("rc2 Lottery Community Fund", '<a href="/lottery-community">Lottery Community Fund</a>', ["lottery-community"]),
    ("rc2 Local Events Grants", '<main><a href="/local-events-grants">Local Events Grants</a></main>', ["local-events-grants"]),
    ("rc2 Arts Fellowship", '<a href="/arts-fellowship">Arts Fellowship</a>', ["arts-fellowship"]),
    ("rc2 control Grant events navigation", '<nav><a href="/grant-events">Grant events</a></nav>', []),
    # fixer notes (c1ec802)
    ("fix grant events listings in main",
     '<main><a href="/grant-events">Calendar</a><a href="/opportunities">Upcoming grant events</a></main>', []),
    ("fix fund alongside nested nav, page header and footer",
     '<header><div><a href="/archive-fund">Archive Fund</a></div></header>'
     '<nav><nav><a href="/grant-events">Grant events</a></nav><a href="/archive-scheme">Archive Scheme</a></nav>'
     '<main><a href="/heritage-scheme">Local <em>Heritage</em> Scheme</a></main>'
     '<footer><a href="/footer-fund">Footer Fund</a></footer>', ["heritage-scheme"]),
    ("fix news in a fund name", '<main><a href="/community-news-and-media-fund">Community News and Media Fund</a></main>',
     ["community-news-and-media-fund"]),
    ("fix events at the end of a fund name",
     '<a href="/support-fund-for-community-events">Support Fund for Community Events</a>', ["support-fund-for-community-events"]),
    ("fix smoke page: nav chrome plus main funds",
     '<!doctype html><html><head><title>Grants</title></head><body><nav><a href="">Skip</a>'
     '<a href="https://www.communitymatters.govt.nz/hapai-hapori-privacy-notice">Privacy notice</a>'
     '<a href="https://www.communitymatters.govt.nz/logging-into-the-grants-management-system">Login</a>'
     '<a href="https://www.communitymatters.govt.nz/funding-news">Funding news</a></nav><main>'
     '<a href="https://www.communitymatters.govt.nz/community-organisations-grants-scheme">Community Organisation Grants Scheme (COGS)</a>'
     '<a href="https://www.communitymatters.govt.nz/lottery-fund">Lottery Fund</a></main></body></html>',
     ["community-organisations-grants-scheme", "lottery-fund"]),
    # recheck 3 (#338 c1ec802)
    ("rc3 nav Grant events plus main Local Events Grants",
     '<nav><a href="/grant-events">Grant events</a></nav><main><a href="/local-events-grants">Local Events Grants</a></main>',
     ["local-events-grants"]),
    ("rc3 HTML5 fund cards article>header>h3>a x2",
     card("lottery-community", "Lottery Community Fund") + card("community-events-fund", "Community Events Fund"),
     ["lottery-community", "community-events-fund"]),
    ("rc3 header mega-menu, main tiles, footer sitemap/news",
     SITE_HEADER + '<main><a href="/lottery-community">Lottery Community Fund</a>'
     '<a href="/community-organisations-grants-scheme">Community Organisation Grants Scheme</a></main>' + SITE_FOOTER,
     ["lottery-community", "community-organisations-grants-scheme"]),
    ("rc3 Latest grant news plus COGS",
     '<main><a href="/latest-grant-news">Latest grant news</a>'
     '<a href="/community-organisations-grants-scheme">Community Organisation Grants Scheme</a></main>',
     ["community-organisations-grants-scheme"]),
    ("rc3 unclosed li in header nav",
     '<header><nav><ul><li><a href="/grant-events">Grant events</a><li><a href="/archive-fund">Archive Fund</a></ul></nav></header>'
     '<main><a href="/lottery-community">Lottery Community Fund</a></main>', ["lottery-community"]),
    ("rc3 Events fund plus News and events",
     '<main><a href="/events-fund">Events fund</a><a href="/news-and-events">News and events</a></main>', ["events-fund"]),
    # this round: neighbours of the content-header fix
    ("cards inside main", "<main>" + card("lottery-community", "Lottery Community Fund")
     + card("arts-fellowship", "Arts Fellowship") + "</main>", ["lottery-community", "arts-fellowship"]),
    ("section header holding a fund link",
     '<section><header><h2><a href="/heritage-scheme">Heritage Scheme</a></h2></header></section>', ["heritage-scheme"]),
    ("fund link in an article footer",
     '<article><h3>Lottery</h3><footer><a href="/lottery-community">Lottery Community Fund</a></footer></article>',
     ["lottery-community"]),
    ("header inside main is content",
     '<main><header><h1><a href="/community-events-fund">Community Events Fund</a></h1></header></main>',
     ["community-events-fund"]),
    ("site header wrapped in a layout div is still chrome",
     '<div class="wrapper"><header><a href="/archive-fund">Archive Fund</a></header>'
     '<div class="content"><a href="/heritage-scheme">Heritage Scheme</a></div></div>', ["heritage-scheme"]),
    ("only page header and footer fund links", '<header><a href="/archive-fund">Archive Fund</a></header>'
     '<footer><a href="/footer-fund">Footer Fund</a></footer>', []),
    ("nav inside an article is still navigation",
     '<article><nav><a href="/archive-fund">Archive Fund</a></nav>'
     '<header><h3><a href="/lottery-community">Lottery Community Fund</a></h3></header></article>', ["lottery-community"]),
    ("article card inside page header stays chrome",
     '<header>' + card("archive-fund", "Archive Fund") + '</header>' + card("lottery-community", "Lottery Community Fund"),
     ["lottery-community"]),
    ("news card in article header rejected",
     card("funding-news", "Funding news") + card("lottery-community", "Lottery Community Fund"), ["lottery-community"]),
    ("unclosed card header closes with its article",
     '<article><header><a href="/lottery-community">Lottery Community Fund</a></article>'
     '<footer><a href="/footer-fund">Footer Fund</a></footer>', ["lottery-community"]),
    ("stray closing header outside any header",
     '</header><main><a href="/lottery-community">Lottery Community Fund</a></main>', ["lottery-community"]),
    ("realistic page: chrome + card grid + footer",
     '<!doctype html><html><head><title>Funding | Community Matters</title></head><body>'
     '<a class="skip" href="#main">Skip to main content</a>' + SITE_HEADER
     + '<main id="main"><h1>Find funding</h1><div class="grid">'
     + card("lottery-community", "Lottery Community Fund")
     + card("community-organisations-grants-scheme", "Community Organisation Grants Scheme (COGS)")
     + card("lottery-environment-and-heritage", "Lottery Environment and Heritage Fund")
     + '</div><aside><a href="/funding-news">Funding news</a></aside></main>' + SITE_FOOTER + '</body></html>',
     ["lottery-community", "community-organisations-grants-scheme", "lottery-environment-and-heritage"]),
]


class FundLinkRegressionTable(unittest.TestCase):
    def test_rows(self):
        cli = load_cli()
        args = argparse.Namespace(limit=10, timeout=10, json=True)
        for name, body, expected in ROWS:
            with self.subTest(row=name), patch.object(cli, "fetch_text", return_value=body):
                try:
                    actual = [row["slug"] for row in cli.command_funds(args)["records"]]
                except cli.UpstreamUnavailable:
                    actual = []
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(FundLinkRegressionTable))
    raise SystemExit(0 if result.wasSuccessful() else 1)
