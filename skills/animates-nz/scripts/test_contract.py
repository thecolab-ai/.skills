#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for animates-nz."""
from __future__ import annotations

import gzip
import http.client
import importlib.util
import io
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("animates_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_cli_error(fn, label: str) -> None:
    try:
        fn()
    except cli.CliError:
        return
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"{label}: expected CliError, got {type(exc).__name__}: {exc}") from exc
    raise AssertionError(f"{label}: expected CliError, but call succeeded")


class _ChunkedStream:
    def __init__(self, url: str, chunks: list[bytes], encoding: str = "") -> None:
        self.url = url
        self._chunks = list(chunks)
        self.headers = {"Content-Encoding": encoding}

    def geturl(self) -> str:
        return self.url

    def read(self, size: int = -1) -> bytes:
        if not self._chunks:
            return b""
        return self._chunks.pop(0)

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def fixture_checks() -> None:
    # 1. Top-level JSON-LD array (and whitespace around type attribute) must parse
    array_html = (
        '<script type = "application/ld+json">'
        '[{"@type":"WebPage","name":"Animates"},'
        '{"@type":"Product","name":"K9 Natural Freeze Dried","sku":"K9-1",'
        '"offers":{"@type":"Offer","price":"34.99","priceCurrency":"NZD","availability":"https://schema.org/InStock"}}]'
        "</script>"
    )
    parsed = cli.parse_product(array_html, "https://www.animates.co.nz/k9.html")
    assert parsed is not None and parsed["name"] == "K9 Natural Freeze Dried" and parsed["price"] == 34.99

    # Valid @graph JSON-LD continues to parse
    graph_html = (
        '<script type="application/ld+json">'
        '{"@graph":[{"@type":"Product","name":"Graph Food","sku":"GF-1",'
        '"offers":{"@type":"Offer","price":"19.50","priceCurrency":"NZD"}}]}'
        "</script>"
    )
    parsed_graph = cli.parse_product(graph_html, "https://www.animates.co.nz/gf.html")
    assert parsed_graph is not None and parsed_graph["name"] == "Graph Food" and parsed_graph["price"] == 19.5

    # 2. Host allowlist must match SKILL.md (www.animates.co.nz only, not bare apex host)
    assert cli.is_allowed_url("https://www.animates.co.nz/dog-food.html")
    apex = ".".join(("animates", "co", "nz"))
    assert not cli.is_allowed_url(f"https://{apex}/dog-food.html")

    # 3. Sitemap streaming: chunk-boundary multi-byte UTF-8 and gzip flush/truncation
    title_with_macron = "K\u0101k\u0101po Natural Treat"
    xml_bytes = (
        f'<?xml version="1.0" encoding="UTF-8"?><urlset>'
        f'<url><loc>https://www.animates.co.nz/treat.html</loc>'
        f'<image:image><image:title>{title_with_macron}</image:title></image:image></url>'
        f"</urlset>"
    ).encode("utf-8")
    # Split right through the middle of the 2-byte UTF-8 macron 'ā' (0xc4 0x81)
    macron_pos = xml_bytes.index("\u0101".encode("utf-8"))
    split_chunks = [xml_bytes[: macron_pos + 1], xml_bytes[macron_pos + 1 :]]

    sitemap_index = b'<sitemapindex><sitemap><loc>https://www.animates.co.nz/media/sitemapproduct.xml</loc></sitemap></sitemapindex>'
    orig_build = cli.urllib.request.build_opener

    class _SplitOpener:
        def open(self, req, timeout=None):
            if req.full_url == cli.SITEMAP_INDEX:
                return _ChunkedStream(req.full_url, [sitemap_index])
            return _ChunkedStream(req.full_url, split_chunks)

    cli.urllib.request.build_opener = lambda *h: _SplitOpener()
    try:
        matches, _, _ = cli.sitemap_matches("treat", 5, 10)
        assert matches == [("https://www.animates.co.nz/treat.html", title_with_macron)], f"UTF-8 split corrupted title: {matches!r}"
    finally:
        cli.urllib.request.build_opener = orig_build

    # Truncated gzip sitemap must fail closed with CliError
    gz_full = gzip.compress(xml_bytes)
    gz_truncated = gz_full[:-12]

    class _TruncGzOpener:
        def open(self, req, timeout=None):
            if req.full_url == cli.SITEMAP_INDEX:
                return _ChunkedStream(req.full_url, [sitemap_index])
            return _ChunkedStream(req.full_url, [gz_truncated], encoding="gzip")

    cli.urllib.request.build_opener = lambda *h: _TruncGzOpener()
    try:
        assert_cli_error(lambda: cli.sitemap_matches("nonexistentword", 5, 10), "truncated gzip sitemap rejected")
    finally:
        cli.urllib.request.build_opener = orig_build

    # 4. Stream / socket errors must map to CliError (never uncaught HTTPException/OSError)
    for exc_obj in (http.client.IncompleteRead(b"part"), ConnectionResetError("reset")):
        class _ErrOpener:
            def open(self, req, timeout=None, e=exc_obj):
                raise e

        cli.urllib.request.build_opener = lambda *h, o=_ErrOpener(): o
        try:
            assert_cli_error(lambda: cli.fetch_text(cli.BASE + "/test.html"), f"fetch_text handles {type(exc_obj).__name__}")
        finally:
            cli.urllib.request.build_opener = orig_build

    # 5. search_ids fails closed on non-dict or schema-drifted JSON
    orig_fetch = cli.fetch_text
    try:
        for bad_json in ("[]", "null", '{"unexpected": true}', '{"items": "not-a-list"}'):
            cli.fetch_text = lambda url, timeout=10, max_bytes=cli.MAX_PAGE_BYTES, b=bad_json: (b, url)
            assert_cli_error(lambda: cli.search_ids("dog food", 5, 10), f"bad search_ids JSON {bad_json}")
    finally:
        cli.fetch_text = orig_fetch

    # 6. When no product page can be read, the error says why (it hid that the site had refused the request).
    refused = "HTTP 403 from https://www.animates.co.nz/x.html"
    def _refuse(value, timeout):
        raise cli.CliError(refused)
    kept = cli.search_ids, cli.sitemap_matches, cli.get_product
    cli.get_product = _refuse
    cli.sitemap_matches = lambda *a: ([("https://www.animates.co.nz/x.html", None)], cli.SITEMAP_INDEX, 1)
    try:
        for ids in (["42"], []):
            cli.search_ids = lambda *a, ids=ids: (ids, len(ids), cli.SEARCH_API)
            try:
                cli.search("dog food", 1, 10)
            except cli.CliError as exc:
                assert refused in str(exc), exc
            else:
                raise AssertionError("search with no readable product page must fail")
    finally:
        cli.search_ids, cli.sitemap_matches, cli.get_product = kept


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
