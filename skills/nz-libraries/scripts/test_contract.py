#!/usr/bin/env python3
"""Deterministic repository contract and regression tests for nz-libraries."""
from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"

sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def _read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _run_cmd(argv: list[str]) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    args = cli.build_parser().parse_args(argv)
    with redirect_stdout(out), redirect_stderr(err):
        try:
            args.func(args)
            rc = 0
        except SystemExit as exc:
            rc = int(exc.code) if isinstance(exc.code, int) else 1
    return rc, out.getvalue(), err.getvalue()


def test_fail_closed_outages_and_partial_success() -> None:
    # 1. cmd_branches total outage across all branch networks -> classified exit codes 5 / 4 / 6
    for code, msg in [(5, "upstream timeout"), (4, "blocked by WAF"), (6, "schema changed")]:
        with mock.patch.object(cli, "all_branches_for", side_effect=cli.SkillError(msg, code=code)):
            rc, stdout, _ = _run_cmd(["branches", "--json"])
            assert rc == code, f"expected {code}, got {rc}: {stdout}"
            payload = json.loads(stdout)
            assert payload["count"] == 0 and len(payload["errors"]) == 3, payload

            rc_single, stdout_single, _ = _run_cmd(["branches", "--network", "wellington", "--json"])
            assert rc_single == code, f"expected {code}, got {rc_single}"
            assert len(json.loads(stdout_single)["errors"]) == 1

    # Partial success in cmd_branches (>=1 succeeds, others fail) -> exit 0 with results + errors
    def partial_branches(key: str):
        if key == "auckland":
            return [{"network": "auckland", "name": "Central City Library", "address": "44 Lorne St", "hours": {}}]
        raise cli.SkillError(f"{key} down", code=5)

    with mock.patch.object(cli, "all_branches_for", side_effect=partial_branches):
        rc, stdout, _ = _run_cmd(["branches", "--json"])
        assert rc == 0, rc
        payload = json.loads(stdout)
        assert payload["count"] == 1 and len(payload["errors"]) == 2, payload

    # 2. cmd_search WITHOUT --network total outage -> fail closed with 5 / 4 / 6 (never 0)
    for code, msg in [(5, "upstream timeout"), (4, "blocked"), (6, "bad JSON")]:
        with mock.patch.object(cli, "search_network", side_effect=cli.SkillError(msg, code=code)):
            rc, stdout, _ = _run_cmd(["search", "hobbit", "--json"])
            assert rc == code, f"expected {code}, got {rc}: {stdout}"
            payload = json.loads(stdout)
            assert payload["count"] == 0 and len(payload["errors"]) == 6, payload

    # Partial success in cmd_search (1 succeeds with 0 results, 5 fail) -> exit 0 + errors
    def partial_search(key: str, query: str, limit: int):
        if key == "auckland":
            return {"network": "auckland", "total_results": 0, "results": []}
        raise cli.SkillError(f"{key} timeout", code=5)

    with mock.patch.object(cli, "search_network", side_effect=partial_search):
        rc, stdout, _ = _run_cmd(["search", "unlikely-title", "--json"])
        assert rc == 0, rc
        payload = json.loads(stdout)
        assert payload["count"] == 0 and len(payload["errors"]) == 5, payload

    # 3. cmd_branch total outage -> fail closed with 5 / 4 (not exit 1 "no branch matched")
    for code, msg in [(5, "upstream timeout"), (4, "blocked")]:
        with mock.patch.object(cli, "all_branches_for", side_effect=cli.SkillError(msg, code=code)):
            rc, stdout, _ = _run_cmd(["branch", "Central", "--json"])
            assert rc == code, f"expected {code}, got {rc}: {stdout}"
            payload = json.loads(stdout)
            assert "no branch matched" not in payload["error"].lower(), payload
            assert len(payload["errors"]) == 3, payload

    # Partial success in cmd_branch -> exit 0 with matched branch + errors
    with mock.patch.object(cli, "all_branches_for", side_effect=partial_branches):
        rc, stdout, _ = _run_cmd(["branch", "Central", "--json"])
        assert rc == 0, rc
        payload = json.loads(stdout)
        assert payload["branch"]["name"] == "Central City Library"
        assert len(payload["errors"]) == 2, payload

    # Neighbouring valid case: all networks succeed but query matches nothing -> exit 1 "no branch matched"
    with mock.patch.object(cli, "all_branches_for", return_value=[]):
        rc, stdout, _ = _run_cmd(["branch", "Nonexistent", "--json"])
        assert rc == 1, rc
        assert "no branch matched" in json.loads(stdout)["error"].lower()

    # cmd_book & cmd_availability propagate classified exit code
    with mock.patch.object(cli, "get_book", side_effect=cli.SkillError("blocked", code=4)):
        rc, _, _ = _run_cmd(["book", "auckland:abc", "--json"])
        assert rc == 4, rc
    with mock.patch.object(cli, "get_availability", side_effect=cli.SkillError("bad schema", code=6)):
        rc, _, _ = _run_cmd(["availability", "auckland:abc", "--json"])
        assert rc == 6, rc


def test_request_json_vega_expect_json_allowlist_and_nan() -> None:
    captured: dict = {}

    def fake_fetch_bytes(url: str, **kw):
        captured.clear()
        captured.update(kw)
        return _read_fixture("auckland_vega_search.json").encode("utf-8"), "application/json", url

    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        with mock.patch.object(cli, "auckland_customer_domain", return_value="elgar.ap.iiivega.com"):
            res = cli.auckland_search("The Luminaries", 5)

    assert captured.get("expect_json") is True, captured
    assert set(captured.get("allowed_hosts") or ()) == set(cli.ALLOWED_HOSTS), captured
    assert res["total_results"] == 1
    assert len(res["results"]) == 1
    book = res["results"][0]
    assert book["title"] == "The Luminaries"
    assert book["author"] == "Catton, Eleanor"
    assert book["isbn"] == "9781869407742"
    assert "Book" in book["format"] and "eBook" in book["format"]

    # HTML WAF interstitial at HTTP 200 on Vega JSON API must trigger nzfetch.Blocked -> exit code 4
    class FakeHTMLResp:
        headers = {"Content-Type": "text/html; charset=utf-8"}
        def geturl(self):
            return "https://ap.iiivega.com/api/search-result/search/format-groups"
        def read(self, n=-1):
            if getattr(self, "_done", False):
                return b""
            self._done = True
            return b"<html><body>Access Denied Interstitial</body></html>"

    class FakeDirectOpener:
        def open(self, req, timeout=None):
            return FakeHTMLResp()

    with mock.patch.object(cli.nzfetch, "proxy_url", return_value=""), \
            mock.patch.object(cli.nzfetch.urllib.request, "build_opener", return_value=FakeDirectOpener()):
        try:
            cli.request_json(
                "https://ap.iiivega.com/api/search-result/search/format-groups",
                headers={"Accept": "application/json"},
            )
            raise AssertionError("expected SkillError(code=4) on HTML WAF challenge for JSON endpoint")
        except cli.SkillError as exc:
            assert exc.code == 4, f"expected code 4 (blocked), got {exc.code}: {exc}"

    # Disallowed host rejected before outbound fetch
    try:
        cli.request_text("https://evil.example.invalid/data")
        raise AssertionError("expected SkillError on disallowed host")
    except cli.SkillError as exc:
        assert exc.code == 5, exc.code

    # Non-finite JSON constants rejected with schema failure (code 6)
    with mock.patch.object(cli, "request_text", return_value='{"totalResults": NaN, "data": []}'):
        try:
            cli.request_json("https://ap.iiivega.com/api/test")
            raise AssertionError("expected SkillError(code=6) on NaN JSON")
        except cli.SkillError as exc:
            assert exc.code == 6, exc.code

    # allow_nan=False enforced on emit()
    try:
        with redirect_stdout(io.StringIO()):
            cli.emit({"value": float("nan")}, True, lambda _: None)
        raise AssertionError("expected ValueError when emitting NaN")
    except ValueError:
        pass


def test_kotui_opener_allowlist_bounded_read_and_status_codes() -> None:
    called = False

    class GuardOpener:
        def open(self, req, timeout=None):
            nonlocal called
            called = True
            raise AssertionError("opener.open must not be called for disallowed host")

    # 1. Disallowed initial host rejected before opening
    try:
        cli.request_text("https://evil.example.invalid/pwn", opener=GuardOpener())
        raise AssertionError("expected SkillError on disallowed host")
    except cli.SkillError as exc:
        assert exc.code == 5, exc.code
        assert not called

    # 2. Disallowed final URL after redirect rejected
    class FakeHeaders:
        def get_content_charset(self):
            return "utf-8"

    class RedirectedResp:
        headers = FakeHeaders()
        def __enter__(self):
            return self
        def __exit__(self, *a):
            pass
        def geturl(self):
            return "https://evil.example.invalid/redirected"
        def read(self, n=-1):
            return b"ok"

    class RedirectOpener:
        def open(self, req, timeout=None):
            return RedirectedResp()

    try:
        cli.request_text("https://ent.kotui.org.nz/client/en_AU/hamilton/", opener=RedirectOpener())
        raise AssertionError("expected SkillError on disallowed redirect target")
    except cli.SkillError as exc:
        assert exc.code == 5, exc.code

    # 3. _AllowlistRedirectHandler blocks cross-host redirect and HTTPS->HTTP downgrade
    handler = cli._AllowlistRedirectHandler()
    req = urllib.request.Request("https://ent.kotui.org.nz/client/en_AU/hamilton/")
    for bad_url in [
        "https://evil.example.invalid/steal",
        "http://ent.kotui.org.nz/client/en_AU/hamilton/",
    ]:
        try:
            handler.redirect_request(req, None, 302, "Found", Message(), bad_url)
            raise AssertionError(f"expected SkillError for redirect to {bad_url}")
        except cli.SkillError as exc:
            assert exc.code == 5, exc.code

    # 4. Bounded read caps response size and uses chunked read(n)
    class OversizedResp:
        headers = FakeHeaders()
        def __init__(self):
            self.calls = 0
            self.read_sizes = []
        def __enter__(self):
            return self
        def __exit__(self, *a):
            pass
        def geturl(self):
            return "https://ent.kotui.org.nz/client/en_AU/hamilton/"
        def read(self, n=-1):
            self.calls += 1
            self.read_sizes.append(n)
            return b"X" * (n if n > 0 else 1024 * 1024)

    oversized = OversizedResp()

    class OversizedOpener:
        def open(self, req, timeout=None):
            return oversized

    with mock.patch.object(cli, "MAX_RESPONSE_BYTES", 128 * 1024):
        try:
            cli.request_text("https://ent.kotui.org.nz/client/en_AU/hamilton/", opener=OversizedOpener())
            raise AssertionError("expected SkillError on oversized response")
        except cli.SkillError as exc:
            assert exc.code == 5, exc.code
            assert all(size > 0 for size in oversized.read_sizes), oversized.read_sizes
            assert oversized.calls <= 4, oversized.calls

    # 5. HTTP 403/429 -> exit 4; HTTP 503 / URLError / TimeoutError -> exit 5
    for status, expected_code in [(403, 4), (429, 4), (503, 5), (500, 5)]:
        http_err = urllib.error.HTTPError(
            "https://ent.kotui.org.nz/client/en_AU/hamilton/",
            status,
            "Err",
            Message(),
            io.BytesIO(b"error body"),
        )

        class ErrOpener:
            def open(self, req, timeout=None, err=http_err):
                raise err

        try:
            cli.request_text("https://ent.kotui.org.nz/client/en_AU/hamilton/", opener=ErrOpener())
            raise AssertionError(f"expected SkillError for HTTP {status}")
        except cli.SkillError as exc:
            assert exc.code == expected_code, f"HTTP {status}: expected {expected_code}, got {exc.code}"

    for err_obj in [urllib.error.URLError("dns failure"), TimeoutError("timed out")]:
        class NetErrOpener:
            def open(self, req, timeout=None, err=err_obj):
                raise err

        try:
            cli.request_text("https://ent.kotui.org.nz/client/en_AU/hamilton/", opener=NetErrOpener())
            raise AssertionError(f"expected SkillError for {err_obj!r}")
        except cli.SkillError as exc:
            assert exc.code == 5, exc.code

    # 6. Neighbouring valid Kotui response under size limit succeeds
    class ValidResp:
        headers = FakeHeaders()
        def __init__(self, body: bytes):
            self._buf = io.BytesIO(body)
        def __enter__(self):
            return self
        def __exit__(self, *a):
            pass
        def geturl(self):
            return "https://ent.kotui.org.nz/client/en_AU/dunedin/search/detailnonmodal/x/one"
        def read(self, n=-1):
            return self._buf.read(n)

    class ValidOpener:
        def open(self, req, timeout=None):
            return ValidResp(_read_fixture("kotui_detail.html").encode("utf-8"))

    body = cli.request_text(
        "https://ent.kotui.org.nz/client/en_AU/dunedin/search/detailnonmodal/x/one",
        opener=ValidOpener(),
    )
    assert "The Bone People" in body


def test_auckland_branches_parser_boundaries() -> None:
    html = _read_fixture("auckland_locations.html")
    with mock.patch.object(cli, "request_text", return_value=html):
        branches = cli.parse_auckland_branches()
    assert len(branches) == 2, branches

    central = branches[0]
    assert central["name"] == "Central City Library"
    assert central["alternate_name"] == "Tāmaki Pātaka Kōrero"
    assert central["address"] == "44-46 Lorne Street, Auckland Central", central
    assert central["hours"]["Monday"] == "9am - 8pm"
    assert central["url"] == "https://www.aucklandlibraries.govt.nz/Pages/location-detail.aspx?LocationID=1"

    whangaparaoa = branches[1]
    assert whangaparaoa["name"] == "Whangaparāoa Library"
    assert whangaparaoa["address"] == "9 Main Street, Stanmore Bay", whangaparaoa
    assert whangaparaoa["hours"]["Monday"] == "9am - 5pm", whangaparaoa
    assert whangaparaoa["hours"]["Sunday"] == "10am - 4pm"


def test_wellington_branches_parser_boundaries() -> None:
    loc_html = _read_fixture("wellington_locations.html")
    hours_html = _read_fixture("wellington_hours.html")
    detail_html = _read_fixture("wellington_branch_detail.html")

    def fake_request(url: str, **kw):
        if url == cli.WCL_LOCATIONS:
            return loc_html
        if url == cli.WCL_HOURS:
            return hours_html
        if url.endswith("/karori/"):
            return detail_html
        return (
            '<h2><span class="bilingual-h2__text--en">Address</span></h2>'
            '<h2><span class="bilingual-h2__text--en">Parking</span></h2>'
            '<div class="rich-text"><p>Free parking behind mall</p></div>'
        )

    with mock.patch.object(cli, "request_text", side_effect=fake_request):
        branches = cli.parse_wellington_branches()

    assert len(branches) == 2, branches
    karori = branches[0]
    assert karori["name"] == "Karori Library"
    assert karori["url"] == "https://www.wcl.govt.nz/visit/locations/karori/", karori
    assert karori["address"] == "247 Karori Road, Karori, Wellington 6012", karori
    assert karori["phone"] == "04 476 8413", karori
    assert karori["email"] == "karori.library@wcc.govt.nz", karori
    assert karori["hours"]["Thursday"] == "9:30am - 8pm"

    te_awe = branches[1]
    assert te_awe["name"] == "Te Awe Library | Brandon Street"
    assert te_awe["url"] == "https://www.wcl.govt.nz/visit/locations/te-awe/", te_awe
    # Address section had no rich-text -> must NOT leak Parking section's text
    assert te_awe["address"] == "", te_awe
    assert te_awe["hours"]["Monday"] == "8:30am - 6pm"

    # Neighbouring valid HTML: bare <a class="tile__link"> without outer .tile wrapper
    bare_html = (
        '<a class="tile__link" href="/visit/locations/promo/">Promo</a>'
        '<a class="tile__link" href="/visit/locations/newtown/"><h2 class="tile__title">Newtown Library</h2></a>'
    )
    tiles = cli.extract_wellington_tiles(bare_html)
    assert tiles == [("/visit/locations/newtown/", "Newtown Library")], tiles


def test_christchurch_parsers() -> None:
    loc_html = _read_fixture("christchurch_locations.html")
    with mock.patch.object(cli, "request_text", return_value=loc_html):
        branches = cli.parse_christchurch_branches()
    assert len(branches) == 2, branches
    turanga, fendalton = branches
    assert turanga["name"] == "Tūranga"
    assert turanga["address"] == "60 Cathedral Square, Christchurch Central, Canterbury, 8011"
    assert turanga["hours"]["Monday"] == "9:00 AM - 8:00 PM"
    assert turanga["facilities"] == ["Free Wi-Fi", "Study rooms"]
    assert turanga["phone"] == "03 941 7923"
    assert turanga["email"] == "library@ccc.govt.nz"
    assert fendalton["name"] == "Fendalton Library"
    assert fendalton["address"] == "4 Jeffreys Road, Fendalton, 8052"
    assert fendalton["phone"] == "", fendalton  # must not leak footer phone

    search_html = _read_fixture("christchurch_search.html")
    with mock.patch.object(cli, "request_text", return_value=search_html):
        res = cli.bibliocommons_search("christchurch", "Pip Adam", 5)
    assert res["total_results"] == 1
    item = res["results"][0]
    assert item["id"] == "christchurch:S37C2100001"
    assert item["title"] == "Audition"
    assert item["author"] == "Adam, Pip"
    assert item["isbn"] == "9781776920747"
    assert "3 available, 5 total" in item["availability"]

    # Non-finite JSON inside BiblioCommons SSR script rejected with code 6
    bad_ssr = '<script type="application/json" data-iso-key="_0">{"a": Infinity}</script>'
    with mock.patch.object(cli, "request_text", return_value=bad_ssr):
        try:
            cli.bibliocommons_state("christchurch.bibliocommons.com", "/v2/search")
            raise AssertionError("expected SkillError(code=6) on Infinity in BiblioCommons JSON")
        except cli.SkillError as exc:
            assert exc.code == 6, exc.code


def test_sirsi_kotui_parsers_no_cross_row_leaks() -> None:
    search_html = _read_fixture("kotui_search.html")
    with mock.patch.object(cli, "request_text", return_value=search_html):
        res = cli.sirsi_search("hamilton", "bone people", 5)
    assert len(res["results"]) == 2, res
    first, second = res["results"]
    assert first["id"] == "hamilton:SD_ILS:4807407"
    assert first["title"] == "The Bone People"
    assert first["author"] == "Hulme, Keri"
    assert first["year"] == "1985"
    assert first["isbn"] == "9780330293877"
    assert first["summary"] == "Booker Prize winning NZ novel."
    # Second record has empty INITIAL_AUTHOR_SRCH -> must NOT leak PUBDATE_RANGE ("2024")
    assert second["author"] == "", second
    assert second["year"] == "2024", second

    detail_html = _read_fixture("kotui_detail.html")
    # detail0_AUTHOR is empty -> must NOT leak detail1_AUTHOR
    assert cli.sirsi_detail_field(detail_html, "AUTHOR") == ""
    assert cli.sirsi_detail_field(detail_html, "TITLE") == "The Bone People"
    assert cli.sirsi_detail_field(detail_html, "PUBDATE_RANGE") == "1985"
    assert cli.sirsi_detail_field(detail_html, "ISBN") == "9780330293877"

    items = cli.sirsi_items_from_detail(detail_html)
    assert items == [
        {"callnum": "NZ F HUL", "barcode": "31234000001"},
        {
            "location": "Central Dunedin City",
            "callnum": "NZ F HUL c.2",
            "barcode": "31234000002",
            "itype": "Adult Fiction",
        },
    ], items

    # Neighbouring valid Sirsi detail: populated AUTHOR and <td> child item cells
    valid_html = (
        '<div id="detail0_AUTHOR"><div class="AUTHOR_value">Hulme, Keri</div></div>'
        '<table><tr>'
        '<td id="detail0_child0_LOCATION"><div class="LOCATION_value">Hamilton Central</div></td>'
        '<td id="detail0_child0_CALLNUM"><div class="CALLNUM_value">NZ F HUL</div></td>'
        '</tr></table>'
    )
    assert cli.sirsi_detail_field(valid_html, "AUTHOR") == "Hulme, Keri"
    assert cli.sirsi_items_from_detail(valid_html) == [
        {"location": "Hamilton Central", "callnum": "NZ F HUL"}
    ]


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_fail_closed_outages_and_partial_success()
    test_request_json_vega_expect_json_allowlist_and_nan()
    test_kotui_opener_allowlist_bounded_read_and_status_codes()
    test_auckland_branches_parser_boundaries()
    test_wellington_branches_parser_boundaries()
    test_christchurch_parsers()
    test_sirsi_kotui_parsers_no_cross_row_leaks()
    print("[PASS] nz-libraries fail-closed outage, allowlist/bounds, JSON challenge, and parser boundary tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
