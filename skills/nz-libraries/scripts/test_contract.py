#!/usr/bin/env python3
"""Deterministic repository contract and regression tests for nz-libraries."""
from __future__ import annotations

import contextlib
import copy
import datetime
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

    # request_json tells a block page from an unreadable reply itself (tests/test_json_replies.py).
    assert captured.get("expect_json") is False, captured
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

    # Regression: an error page that stalled partway ended in a traceback.
    class Stalls(io.BytesIO):
        def read(self, *_args):
            raise TimeoutError("The read operation timed out")

    class StallOpener:
        def open(self, req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 503, "Err", Message(), Stalls())

    try:
        cli.request_text("https://ent.kotui.org.nz/client/en_AU/hamilton/", opener=StallOpener())
        raise AssertionError("expected SkillError for a stalled error page")
    except cli.SkillError as exc:
        assert exc.code == 5 and "HTTP 503" in str(exc), exc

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
    """Christchurch reads the public JSON; its web pages are behind a bot check."""
    today = datetime.date(2026, 12, 22)
    locations = json.loads(_read_fixture("christchurch_locations.json"))
    with mock.patch.object(cli, "request_json", return_value=locations):
        akaroa, turanga = cli.parse_christchurch_branches(today)
        later = cli.parse_christchurch_branches(datetime.date(2027, 12, 1))
    assert akaroa["name"] == "Akaroa Library" and akaroa["address"] == "2 Selwyn Avenue, Akaroa, 7520", akaroa
    assert akaroa["hours"]["Monday"] == "10:00am - 4:30pm" and akaroa["hours"]["Sunday"] == "Closed", akaroa
    assert akaroa["phone"] == "03-941 7923", akaroa
    eve = turanga["special_hours"][0]
    assert eve["from"] == "2026-12-24" and eve["closes"] == "6:00pm" and eve["opens"] is None, eve
    assert akaroa["special_hours"][0]["name"] == "Christmas" and cli.special_hours_text(akaroa["special_hours"][0]).endswith("(closed)")
    assert cli.branch_score(turanga["name"], "turanga") == 100
    assert later[0]["special_hours"] == []  # past closures are dropped
    # Regression: a change of hours whose details were not in the reply was left out without a word.
    assert akaroa["special_hours_complete"] and turanga["special_hours_complete"] and "hours_warning" not in turanga
    for damage in (lambda held, key: held.pop(key), lambda held, key: held[key].update(endDate=None)):
        partial = json.loads(json.dumps(locations))
        held = partial["entities"]["specialHours"]
        damage(held, next(key for key, entry in held.items() if entry["startDate"] == "2026-12-24"))
        with mock.patch.object(cli, "request_json", return_value=partial):
            branch = next(b for b in cli.parse_christchurch_branches(today) if b["name"] == turanga["name"])
        assert branch["special_hours_complete"] is False and all(day["from"] != "2026-12-24" for day in branch["special_hours"]), branch
        for show in (lambda: cli.print_branch({"branch": branch}), lambda: cli.print_branches({"branches": [branch]})):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                show()
            assert "INCOMPLETE: The library lists 1 more change(s)" in out.getvalue(), out.getvalue()
    # Regression: the list of branches printed only the first four, so New Year's Day looked like a usual Friday.
    many = [{"from": f"2027-01-0{n}", "to": f"2027-01-0{n}", "name": "Holiday", "opens": None, "closes": None} for n in range(1, 8)]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.print_branches({"branches": [{**turanga, "special_hours": many}]})
    assert all(f"{day['from']}: Holiday (closed)" in out.getvalue() for day in many), out.getvalue()

    search = json.loads(_read_fixture("christchurch_search.json"))
    with mock.patch.object(cli, "request_json", return_value=search):
        res = cli.bibliocommons_search("christchurch", "dune", 1)
    assert res["total_results"] == 165 and len(res["results"]) == 1, res
    item = res["results"][0]
    assert (item["id"], item["title"], item["author"]) == ("christchurch:S37C1160", "Dune", "Herbert, Frank, 1920-1986")
    assert "0 available, 5 total" in item["availability"]

    availability = json.loads(_read_fixture("christchurch_availability.json"))
    with mock.patch.object(cli, "request_json", side_effect=[search, availability]):
        copies = cli.bibliocommons_availability("christchurch", "S37C1160")
    assert copies["available_copies"] == 0 and copies["locations"][0]["branch"] == "Fendalton Library", copies
    # Regression: an e-book with every loan out was also shown as available at the Digital Library.
    ebook = copy.deepcopy(availability)
    ebook["entities"]["availabilities"]["S37C1160"].update(bibType="DIGITAL", totalCopies=3, heldCopies=5)
    link = {"collection": "eResource", "branch": {"name": "Digital Library"}, "availability": {
        "status": "AVAILABLE", "circulationType": "NON_CIRCULATING", "libraryUseOnly": False, "libraryStatus": "AVAILABLE_NOT_HOLDABLE", "statusType": "AVAILABLE"}}
    ebook["entities"]["bibItems"] = {"1": link}
    with mock.patch.object(cli, "request_json", side_effect=[search, ebook]):
        out = cli.bibliocommons_availability("christchurch", "S37C1160")
    assert (out["locations"][0]["available"], out["locations"][0]["status"]) == (False, "UNAVAILABLE") and "digital title" in out["note"], out
    ebook["entities"]["availabilities"]["S37C1160"].update(status="AVAILABLE", statusType="AVAILABLE", availableCopies=1)
    with mock.patch.object(cli, "request_json", side_effect=[search, ebook]):
        out = cli.bibliocommons_availability("christchurch", "S37C1160")
    assert out["locations"][0]["available"] is True and out["note"] is None, out
    reference = copy.deepcopy(availability)
    first_copy = next(iter(reference["entities"]["bibItems"].values()))
    first_copy["availability"].update(status="LIBRARY_USE_ONLY", libraryStatus="LIBRARY_USE_ONLY", libraryUseOnly=True, statusType="AVAILABLE", circulationType="NON_CIRCULATING")
    with mock.patch.object(cli, "request_json", side_effect=[search, reference]):
        out = cli.bibliocommons_availability("christchurch", "S37C1160")
    assert out["locations"][0]["library_use_only"] is True and "not borrowed" in out["note"], out
    # Copies counted but not listed, or a copy with no status, must not read as "none on the shelf".
    unlisted, unstated = copy.deepcopy(availability), copy.deepcopy(availability)
    unlisted["entities"]["bibItems"] = {}
    for entry in unstated["entities"]["bibItems"].values():
        entry["availability"] = {}
    with mock.patch.object(cli, "request_json", side_effect=[search, unlisted]):
        try:
            cli.bibliocommons_availability("christchurch", "S37C1160")
        except cli.SkillError as exc:
            assert exc.code == 6 and "listed none" in str(exc)
        else:
            raise AssertionError("copies counted but not listed were accepted")
    with mock.patch.object(cli, "request_json", side_effect=[search, unstated]):
        assert {item["available"] for item in cli.bibliocommons_availability("christchurch", "S37C1160")["locations"]} == {None}
    assert cli.bibliocommons_hours({"sortedHours": [{"day": "SUNDAY", "hours": None}]}) == {"Sunday": "Closed"}
    try:
        cli.bibliocommons_hours({"sortedHours": [{"day": "SUNDAY"}]})
    except cli.SkillError as exc:
        assert exc.code == 6
    else:
        raise AssertionError("a day with no hours field was read as closed")
    assert copies["locations"][0]["due_date"] == "2026-12-30" and copies["locations"][0]["available"] is False, copies

    def code_of(payload, call) -> int:
        with mock.patch.object(cli, "request_json", return_value=payload):
            try:
                call()
            except cli.SkillError as exc:
                return exc.code
        return 0

    short = json.loads(json.dumps(locations))
    short["locations"]["results"].pop()
    assert code_of(short, cli.parse_christchurch_branches) == 6
    assert code_of({"entities": {}}, cli.parse_christchurch_branches) == 6
    for bad in ({}, {"entities": {"bibs": {}}}, {**search, "catalogSearch": {"results": [], "pagination": {"count": 9}}}):
        assert code_of(bad, lambda: cli.bibliocommons_search("christchurch", "x", 5)) == 6, bad
    empty = {"catalogSearch": {"results": [], "pagination": {"count": 0}}, "entities": {"bibs": {}}}
    assert code_of(empty, lambda: cli.bibliocommons_search("christchurch", "x", 5)) == 0
    # An unknown record must never come back as some other book.
    assert code_of(search, lambda: cli.bibliocommons_book("christchurch", "S37C404")) == 2


def test_blocked_libraries_are_labelled() -> None:
    rc, payload, out, _ = _run_transport(["networks", "--json"], lambda u, m: b"")
    assert rc == 0, out
    access = {item["key"]: item["access"] for item in payload["networks"]}
    assert set(access) == set(cli.NETWORKS), access
    assert {key for key, value in access.items() if value == "blocked"} == {"hamilton", "dunedin", "tauranga"}, access

    def search(key, query, limit):
        if cli.ACCESS[key][0] == "blocked":
            raise cli.SkillError("HTTP 403", code=cli.EXIT_BLOCKED)
        return {"results": []}

    stdout = io.StringIO()
    with mock.patch.object(cli, "search_network", side_effect=search), contextlib.redirect_stdout(stdout):
        cli.main(["search", "bone people"])
    text = stdout.getvalue()
    # The old text output printed nothing at all here, which read as "nobody has it".
    assert "No match in: auckland, wellington, christchurch" in text, text
    assert text.count("NOT SEARCHED") == 3 and "hamilton/search/results?qu=bone%20people" in text, text
    stdout = io.StringIO()
    with mock.patch.object(cli, "search_network", side_effect=search), contextlib.redirect_stdout(stdout):
        cli.main(["search", "bone people", "--json"])
    payload = json.loads(stdout.getvalue())
    assert payload["complete"] is False and payload["networks_not_searched"] == ["hamilton", "dunedin", "tauranga"], payload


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


# ---------------------------------------------------------------------------
# Transport-level harness: patches urllib.request.OpenerDirector.open so that
# both the nzfetch path and the Sirsi cookie-opener path run their real code.
# ---------------------------------------------------------------------------

class _FakeHTTPResponse:
    def __init__(self, url: str, body: bytes, content_type: str = "text/html; charset=utf-8", final_url: str | None = None):
        self._buf = io.BytesIO(body)
        self._url = final_url or url
        self.status = 200
        self.code = 200
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def geturl(self):
        return self._url

    def getcode(self):
        return 200

    def info(self):
        return self.headers

    def read(self, n=-1):
        return self._buf.read() if n is None or n < 0 else self._buf.read(n)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class _ZeroStream:
    """A body that never ends (only the bounded reader may stop it)."""

    def __init__(self):
        self.total = 0

    def read(self, n=-1):
        n = 65536 if n is None or n < 0 else n
        self.total += n
        return b"x" * n


def _transport(route):
    """route(url, method) -> bytes | (bytes, content_type) | (bytes, content_type, final_url) | Exception."""

    def fake_open(self, req, data=None, timeout=None):
        url = req.full_url if isinstance(req, urllib.request.Request) else str(req)
        method = req.get_method() if isinstance(req, urllib.request.Request) else "GET"
        result = route(url, method)
        if isinstance(result, BaseException):
            raise result
        if isinstance(result, _FakeHTTPResponse):
            return result
        if isinstance(result, bytes):
            return _FakeHTTPResponse(url, result)
        return _FakeHTTPResponse(url, *result)

    return mock.patch.multiple(
        "urllib.request.OpenerDirector", open=fake_open
    )


def _run_transport(argv: list[str], route) -> tuple[int, dict | None, str, str]:
    cli._AUCKLAND_CUSTOMER_DOMAIN = "elgar.ap.iiivega.com"
    with _transport(route), mock.patch.object(cli.nzfetch, "proxy_url", return_value=""):
        rc, out, err = _run_cmd(argv)
    assert "Traceback" not in err, err
    try:
        payload = json.loads(out) if out.strip() else None
    except json.JSONDecodeError:
        payload = None
    return rc, payload, out, err


def _all_down(url, method):
    return urllib.error.URLError("connection refused (offline test)")


WCL_HOURS_HTML = (
    "<table><tr><th>Location</th><th>Mon</th><th>Tue</th><th>Wed</th><th>Thu</th><th>Fri</th><th>Sat</th><th>Sun</th></tr>"
    "<tr><td>Karori Library</td>" + "<td>9am - 5pm</td>" * 7 + "</tr>"
    "<tr><td>Newtown Library</td>" + "<td>10am - 5pm</td>" * 7 + "</tr>"
    "<tr><td>Johnsonville Library | Waitohi</td>" + "<td>8am - 8pm</td>" * 7 + "</tr>"
    "</table>"
)


def _wellington_route(locations_html: str):
    def route(url, method):
        if url == cli.WCL_LOCATIONS:
            return locations_html.encode("utf-8")
        if url == cli.WCL_HOURS:
            return WCL_HOURS_HTML.encode("utf-8")
        if url.startswith(cli.WCL_BASE + "/visit/locations/"):
            return b"<html><body><p>No address section</p></body></html>"
        return urllib.error.URLError("unexpected URL in test: " + url)

    return route


def _tile(slug: str, name: str, cls: str = "tile tile--location", tag: str = "div") -> str:
    return (
        f'<{tag} class="{cls}"><a class="tile__link" href="/visit/locations/{slug}/">'
        f'<h2 class="tile__title">{name}</h2></a></{tag}>'
    )


def test_wellington_tile_class_tokens_exact() -> None:
    three = _tile("karori", "Karori Library") + _tile("newtown", "Newtown Library") + _tile("johnsonville", "Johnsonville Library | Waitohi")
    expected = ["Karori Library", "Newtown Library", "Johnsonville Library | Waitohi"]

    # --- failing input (review r1): `tile-grid` wrapper must not be treated as a `tile` ---
    html = f'<html><body><div class="tile-grid">{three}</div></body></html>'
    rc, payload, out, _ = _run_transport(["branches", "--network", "wellington", "--json"], _wellington_route(html))
    assert rc == 0, (rc, out)
    names = [b["name"] for b in payload["branches"]]
    assert names == expected, names
    assert payload["branches"][1]["url"] == "https://www.wcl.govt.nz/visit/locations/newtown/", payload
    assert payload["branches"][0]["hours"]["Monday"] == "9am - 5pm", payload

    # --- failing input variant: `<ul class="tile-grid">` around `<li class="tile">` ---
    li_three = "".join(_tile(s, n, "tile", "li") for s, n in [("karori", "Karori Library"), ("newtown", "Newtown Library"), ("johnsonville", "Johnsonville Library | Waitohi")])
    html = f'<div class="tile-grid"><ul class="tile-grid__list">{li_three}</ul></div>'
    assert [t[1] for t in cli.extract_wellington_tiles(html)] == expected

    # --- passing probe r2: ul.tiles > li.tile, h2 nested in a div inside the link, plus hours ---
    r2 = (
        '<ul class="tiles">'
        '<li class="tile"><a class="tile__link" href="/visit/locations/karori/"><div class="tile__body">'
        '<h2 class="tile__title">Karori Library</h2></div></a></li>'
        '<li class="tile"><a class="tile__link" href="/visit/locations/newtown/"><div class="tile__body">'
        '<h2 class="tile__title">Newtown Library</h2></div></a></li>'
        '</ul>'
    )
    rc, payload, out, _ = _run_transport(["branches", "--network", "wellington", "--json"], _wellington_route(r2))
    assert rc == 0, (rc, out)
    assert [b["name"] for b in payload["branches"]] == ["Karori Library", "Newtown Library"], payload
    assert payload["branches"][0]["hours"]["Monday"] == "9am - 5pm", payload

    # --- passing probe a7: shipped fixture (promo tile with no h2 before Karori) through transport ---
    rc, payload, out, _ = _run_transport(
        ["branches", "--network", "wellington", "--json"], _wellington_route(_read_fixture("wellington_locations.html"))
    )
    assert rc == 0, (rc, out)
    karori = payload["branches"][0]
    assert karori["name"] == "Karori Library" and karori["url"].endswith("/visit/locations/karori/"), karori

    # --- own nearby rows ---
    # Modifier-only classes (`tile--featured`, `tile__link--more`) are not the tokens themselves.
    html = (
        '<div class="tile--featured"><a class="tile__link--more" href="/visit/locations/promo/">'
        '<h2 class="tile__title--promo">Promo</h2></a></div>'
        f'<div class="tiles">{_tile("karori", "Karori Library", "tile")}{_tile("newtown", "Newtown Library", "card tile")}</div>'
    )
    assert cli.extract_wellington_tiles(html) == [
        ("/visit/locations/karori/", "Karori Library"),
        ("/visit/locations/newtown/", "Newtown Library"),
    ], cli.extract_wellington_tiles(html)
    # Attribute order, single quotes, extra whitespace and an <article> container.
    html = (
        "<article data-x='1' class='  tile\n tile--location '><a href='/visit/locations/karori/' class='tile__link'>"
        "<h2 id='t1' class='tile__title'>Karori Library</h2></a></article>"
    )
    assert cli.extract_wellington_tiles(html) == [("/visit/locations/karori/", "Karori Library")]
    # A `rich-text-intro` div before the real `rich-text` must not be taken as the address block.
    detail = (
        '<h2><span class="bilingual-h2__text--en">Address</span></h2>'
        '<div class="rich-text-intro"><p>Find us here</p></div>'
        '<div class="rich-text"><p>247 Karori Road, Karori, Wellington 6012</p></div>'
    )
    with mock.patch.object(cli, "request_text", return_value=detail):
        branch = cli.enrich_wellington_branch({"url": "https://www.wcl.govt.nz/visit/locations/karori/"})
    assert branch["address"] == "247 Karori Road, Karori, Wellington 6012", branch


def test_hawk_probe_rows_through_transport() -> None:
    # a1: branches, every upstream URLError -> exit 5 with 3 errors
    rc, payload, out, _ = _run_transport(["branches", "--json"], _all_down)
    assert rc == 5 and payload["count"] == 0 and len(payload["errors"]) == 3, (rc, out)

    # a2: search without --network, all six down -> exit 5
    rc, payload, out, _ = _run_transport(["search", "hobbit", "--json"], _all_down)
    assert rc == 5 and payload["count"] == 0 and len(payload["errors"]) == 6, (rc, out)

    # a3: branch Karori, all down -> exit 5 with upstream errors, not "no branch matched"
    rc, payload, out, err = _run_transport(["branch", "Karori", "--json"], _all_down)
    assert rc == 5, (rc, out, err)
    assert "no branch matched" not in (out + err), (out, err)

    # a4: Vega JSON POST answered with an HTML challenge -> blocked (4)
    def vega_challenge(url, method):
        if url.startswith(cli.AUCKLAND_API):
            return (b"<html><head><title>Just a moment...</title></head><body>Checking your browser</body></html>", "text/html; charset=utf-8")
        return urllib.error.URLError("offline")

    rc, payload, out, err = _run_transport(["search", "luminaries", "--network", "auckland", "--json"], vega_challenge)
    assert rc == 4, (rc, out, err)

    # r5: Vega valid JSON, the other five networks down -> exit 0 with 1 result + 5 errors
    vega_body = _read_fixture("auckland_vega_search.json").encode("utf-8")

    def vega_ok(url, method):
        if url.startswith(cli.AUCKLAND_API):
            return (vega_body, "application/json")
        return urllib.error.URLError("offline")

    rc, payload, out, _ = _run_transport(["search", "luminaries", "--json"], vega_ok)
    assert rc == 0 and payload["count"] == 1 and len(payload["errors"]) == 5, (rc, out)

    # h1: Vega {"totalResults": NaN} -> schema (6)
    def vega_nan(url, method):
        return (b'{"totalResults": NaN, "data": []}', "application/json")

    rc, _, out, err = _run_transport(["search", "x", "--network", "auckland", "--json"], vega_nan)
    assert rc == 6, (rc, out, err)

    # h2: Vega returns a JSON list for search and book -> schema (6), no traceback
    def vega_list(url, method):
        return (b"[1, 2, 3]", "application/json")

    for argv in (["search", "x", "--network", "auckland", "--json"], ["book", "auckland:abc123", "--json"]):
        rc, _, out, err = _run_transport(argv, vega_list)
        assert rc == 6, (argv, rc, out, err)

    kotui_detail = _read_fixture("kotui_detail.html").encode("utf-8")

    # a5: Kotui detail final URL off-allowlist -> 5
    def evil_final(url, method):
        return (kotui_detail, "text/html; charset=utf-8", "https://evil.example.invalid/x")

    rc, _, out, err = _run_transport(["book", "dunedin:SD_ILS:1", "--json"], evil_final)
    assert rc == 5 and "allowlist" in (out + err), (rc, out, err)

    # a6: Kotui detail body larger than the 16 MiB bound -> 5 with size-limit message
    stream = _ZeroStream()

    def huge(url, method):
        resp = _FakeHTTPResponse(url, b"")
        resp._buf = stream
        return resp

    rc, _, out, err = _run_transport(["book", "dunedin:SD_ILS:1", "--json"], huge)
    assert rc == 5 and "size limit" in (out + err), (rc, out, err)
    assert stream.total <= cli.MAX_RESPONSE_BYTES + 2 * cli.READ_CHUNK_BYTES, stream.total

    # h4: Sirsi redirects to http downgrade / lookalike host / userinfo / non-default port -> rejected (5)
    handler = cli._AllowlistRedirectHandler()
    req = urllib.request.Request("https://ent.kotui.org.nz/client/en_AU/hamilton/")
    for bad in (
        "http://ent.kotui.org.nz/client/en_AU/hamilton/",
        "https://ent.kotui.org.nz.evil.invalid/client/",
        "https://user:pass@ent.kotui.org.nz/client/",
        "https://ent.kotui.org.nz:8443/client/",
    ):
        try:
            handler.redirect_request(req, None, 302, "Found", Message(), bad)
            raise AssertionError(f"redirect to {bad} was accepted")
        except cli.SkillError as exc:
            assert exc.code == 5, (bad, exc.code)

    # a8 / r3: Sirsi search with real-style multi-token classes and same-title rows
    r3 = (
        '<div id="results_cell0" class="results_cell">'
        '<input type="hidden" value="ent://SD_ILS/0/SD_ILS:100" />'
        '<a id="detailLink0" title="Pōtiki">Pōtiki</a>'
        '<div class="displayElementWrapper INITIAL_AUTHOR_SRCH">'
        '<div class="displayElementLabel text-h5 INITIAL_AUTHOR_SRCH_label">Author</div>'
        '<div class="displayElementText text-p highlightMe INITIAL_AUTHOR_SRCH"><a href="#">Grace, Patricia</a></div></div>'
        '<div class="displayElementWrapper PUBDATE_RANGE">'
        '<div class="displayElementText text-p PUBDATE_RANGE">1986</div></div>'
        '</div>'
        '<div id="results_cell1" class="results_cell">'
        '<input type="hidden" value="ent://SD_ILS/0/SD_ILS:101" />'
        '<a id="detailLink1" title="Pōtiki">Pōtiki</a>'
        '<div class="displayElementWrapper INITIAL_AUTHOR_SRCH">'
        '<div class="displayElementLabel text-h5 INITIAL_AUTHOR_SRCH_label">Author</div></div>'
        '<div class="displayElementWrapper PUBDATE_RANGE">'
        '<div class="displayElementText text-p PUBDATE_RANGE">1995</div></div>'
        '</div><div id="results_wrapper_bottom"></div>'
    )
    rc, payload, out, _ = _run_transport(["search", "potiki", "--network", "hamilton", "--json"], lambda u, m: r3.encode("utf-8"))
    assert rc == 0, (rc, out)
    rows = [(r["raw_id"], r["title"], r["author"], r["year"]) for r in payload["results"]]
    assert rows == [("SD_ILS:100", "Pōtiki", "Grace, Patricia", "1986"), ("SD_ILS:101", "Pōtiki", "", "1995")], rows
    rc, payload, out, _ = _run_transport(
        ["search", "bone people", "--network", "hamilton", "--json"], lambda u, m: _read_fixture("kotui_search.html").encode("utf-8")
    )
    assert rc == 0 and payload["results"][1]["author"] == "", (rc, out)

    # r4 / a9: Kotui detail with multi-class *_value divs and items inside a table
    r4 = (
        "<html><head><title>Pōtiki</title></head><body>"
        '<div id="detail0_TITLE"><div class="displayElementText text-p TITLE_value">Pōtiki / Patricia Grace</div></div>'
        '<div id="detail0_AUTHOR"><div class="displayElementText AUTHOR_value highlightMe">Grace, Patricia</div></div>'
        "<table><tr>"
        '<td id="detail0_child0_LOCATION"><div class="asyncFieldLOCATION LOCATION_value">Hamilton Central</div></td>'
        '<td id="detail0_child0_CALLNUM"><div class="CALLNUM_value text-p">NZ F GRA</div></td>'
        "</tr><tr>"
        '<td id="detail0_child1_LOCATION"><div class="LOCATION_value">Hillcrest</div></td>'
        '<td id="detail0_child1_CALLNUM"><div class="CALLNUM_value">NZ F GRA c.2</div></td>'
        "</tr></table></body></html>"
    )
    rc, payload, out, _ = _run_transport(["book", "hamilton:SD_ILS:100", "--json"], lambda u, m: r4.encode("utf-8"))
    assert rc == 0, (rc, out)
    book = payload.get("book", payload)
    assert book["title"] == "Pōtiki / Patricia Grace" and book["author"] == "Grace, Patricia", book
    assert [(i.get("location"), i.get("callnum")) for i in book["items"]] == [
        ("Hamilton Central", "NZ F GRA"),
        ("Hillcrest", "NZ F GRA c.2"),
    ], book["items"]
    rc, payload, out, _ = _run_transport(["book", "dunedin:SD_ILS:1", "--json"], lambda u, m: kotui_detail)
    assert rc == 0, (rc, out)
    book = payload.get("book", payload)
    assert book["author"] == "", book
    assert [(i.get("location"), i.get("callnum")) for i in book["items"]] == [
        (None, "NZ F HUL"),
        ("Central Dunedin City", "NZ F HUL c.2"),
    ], book["items"]

    # a11 / r6: Auckland last branch must not take footer hours/address
    rc, payload, out, _ = _run_transport(
        ["branches", "--network", "auckland", "--json"], lambda u, m: _read_fixture("auckland_locations.html").encode("utf-8")
    )
    assert rc == 0, (rc, out)
    whanga = payload["branches"][-1]
    assert whanga["name"] == "Whangaparāoa Library", whanga
    assert whanga["hours"]["Monday"] == "9am - 5pm" and whanga["address"] == "9 Main Street, Stanmore Bay", whanga


def test_blank_or_maintenance_pages_are_not_answers_of_none() -> None:
    """Regression: a blank page read as "0 results, complete" and as a network with no branches."""
    down = "<html><head><title>Down for maintenance</title></head><body><h1>Back soon</h1></body></html>"
    wall = "<html><body><h1>Access denied</h1></body></html>"
    calls = (["search", "kiwi", "--network", "wellington"], ["book", "wellington:1:2"], ["availability", "wellington:1:2"],
             ["branches", "--network", "wellington"], ["branches", "--network", "auckland"], ["search", "kiwi", "--network", "hamilton"],
             ["book", "hamilton:SD_ILS:1"], ["availability", "hamilton:SD_ILS:1"])
    for argv in calls:
        for page, code in (("", 6), (down, 6), (wall, 4)):
            rc, payload, out, err = _run_transport([*argv, "--json"], lambda url, method: page.encode())
            assert rc == code, (argv, page[:30], rc, out[:200], err[:200])
            assert not (payload or {}).get("complete") and not (payload or {}).get("results"), payload
    # The hours page can fail on its own.
    rc, _, out, _ = _run_transport(["branches", "--network", "wellington", "--json"],
                                   lambda url, method: _tile("karori", "Karori Library").encode() if url == cli.WCL_LOCATIONS else down.encode())
    assert rc == 6, (rc, out)
    for body in ({}, {"totalResults": 9, "data": []}, {"data": []}, {"totalResults": 0, "data": None}):
        rc, _, out, _ = _run_transport(["search", "kiwi", "--network", "auckland", "--json"], lambda url, method: (json.dumps(body).encode(), "application/json"))
        assert rc == 6, (body, rc, out)


def test_search_says_when_matches_are_left_out() -> None:
    """Regression: 50 of 678 titles read as the whole answer."""
    for total, shown in ((678, False), (1, True), (None, None)):
        with mock.patch.object(cli, "search_network", lambda *_: {"network": "auckland", "total_results": total, "results": [{"id": "auckland:1", "title": "Kiwi"}]}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["search", "kiwi", "--network", "auckland", "--json"])
            payload = json.loads(out.getvalue())
            assert payload["all_matches_shown"] is shown and payload["complete"] is True, payload
            assert payload["matches"] == [{"network": "auckland", "shown": 1, "total_matches": total}], payload
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["search", "kiwi", "--network", "auckland"])
            assert ("1 of 678" in out.getvalue(), "did not say" in out.getvalue()) == (total == 678, total is None), out.getvalue()


def test_a_library_that_did_not_answer_leaves_the_matches_unknown() -> None:
    """Regression: with every library blocked, the reply said all matches were shown."""
    def search(name, *_):
        if name == "wellington":
            raise cli.SkillError("blocked", code=4)
        return {"network": name, "total_results": 1, "results": [{"id": f"{name}:1", "title": "Kiwi"}]}

    for argv in (["--network", "wellington"], []):
        out = io.StringIO()
        with mock.patch.object(cli, "search_network", search), contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
            cli.main(["search", "kiwi", *argv, "--json"])
        payload = json.loads(out.getvalue())
        assert payload["all_matches_shown"] is None and payload["complete"] is False, payload


def test_a_real_answer_of_none_still_counts() -> None:
    def search(page: str, network: str = "wellington"):
        return _run_transport(["search", "zzz", "--network", network, "--json"], lambda url, method: page.encode())

    rc, payload, _, _ = search('<main><div class="alert">Sorry, your search for Anywhere: zzz (Keywords) did not find any records.</div></main>')
    assert (rc, payload["count"], payload["complete"], payload["all_matches_shown"]) == (0, 0, True, True), payload
    assert search('<main><div class="alert">Please enter something in the search form.</div></main>')[0] == 2
    # Hits the page counts but this tool can't read are not "none".
    assert search('<main data-displaytype="LIST" data-settotal="12"><p>new layout</p></main>')[0] == 6
    assert search("<div>This search returned no results.</div>", "hamilton")[0] == 0
    rc, payload, _, _ = _run_transport(["search", "zzz", "--network", "auckland", "--json"], lambda url, method: (b'{"totalResults":0,"data":[]}', "application/json"))
    assert (rc, payload["count"]) == (0, 0), payload
    with mock.patch.object(cli, "request_text", return_value='<main data-settotal="1301"><fieldset class="card card-list"><a href="/cgi-bin/spydus.exe/FULL/OPAC/BIBENQ/5/7,1">x</a></fieldset></main>'):
        found = cli.wellington_search("kiwi", 5)
    assert (found["total_results"], len(found["results"])) == (1301, 1), found
    # A music record's type is a list; this used to crash.
    for kind, name in ((["Product", "MusicAlbum"], "Abbey Road"), ("Movie", "Frozen"), ("Book", "Kiwi")):
        page = '<title>x | WCL Catalogue</title><a href="/cgi-bin/spydus.exe/XHLD/OPAC/BIBENQ/1/2?RECDISP=REC">Copies</a><script type="application/ld+json">' + json.dumps({"@type": kind, "name": name}) + "</script>"
        with mock.patch.object(cli, "request_text", return_value=page):
            assert cli.wellington_book("1:2")["title"] == name, kind
    # An id from an old search is a bad id, not a book called "Result | WCL Catalogue".
    old = "<title>Result | WCL Catalogue</title><div>Session must be logged in to display this page</div>"
    assert _run_transport(["book", "wellington:1:2", "--json"], lambda url, method: old.encode())[0] == 2
    assert search('<main data-settotal="0"><div class="alert">Your search did not find any records.</div></main>')[0] == 0


def test_wellington_pages_must_be_about_the_record() -> None:
    """Regression: a maintenance page with site-wide data became a book, or a book with no copies."""
    site = '<script type="application/ld+json">{"@type":"WebSite","name":"WCL Catalogue"}</script>'
    link = '<a href="/cgi-bin/spydus.exe/XHLD/OPAC/BIBENQ/1/2?RECDISP=REC">Copies</a>'
    stale = "<p>Session must be logged in to display this page</p>"
    heads = "<table><thead><tr><th>Location</th><th>Collection</th><th>Call number</th><th>{}</th></tr></thead>"
    copies = heads.format("Status/Desc") + "<tr><td>Karori</td><td>Adult</td><td>641</td><td>Available</td></tr></table>"

    def ask(command: str, full: str, xhld: str = copies):
        return _run_transport([command, "wellington:1:2", "--json"], lambda url, method: (xhld if "/XHLD/" in url else full).encode())

    assert ask("book", "<title>Scheduled upgrade</title>" + site)[0] == 6
    assert ask("book", "<title>Result | WCL Catalogue</title>" + site + stale)[0] == 2
    # About half of the real records carry broken details: a trailing comma, or an unescaped quote.
    comma = '<title>x | WCL Catalogue</title><script type="application/ld+json">{"@type":"Book","name":"Kiwi","author":"Lee",}</script>' + link
    rc, payload, _, _ = ask("book", comma)
    assert rc == 0 and '"Kiwi"' in json.dumps(payload) and "Lee" in json.dumps(payload), payload
    quote = '<title>And &quot;I&quot; quote | WCL Catalogue</title><script type="application/ld+json">{"@type":"Book","name":"And "I" quote"}</script>'
    rc, payload, _, _ = ask("book", quote + link)
    assert rc == 0 and "only the title is given" in json.dumps(payload), payload
    assert ask("book", quote)[0] == 6
    assert ask("availability", comma)[0] == 0
    assert ask("availability", comma, '<p class="xerror">None found</p>')[0] == 0
    assert ask("availability", comma, "<table><tr><td>Maintenance in progress</td></tr></table>")[0] == 6
    assert ask("availability", comma, stale)[0] == 2
    # Another record's page is not this record, however well it reads.
    assert ask("book", comma.replace("BIBENQ/1/2", "BIBENQ/1/25"))[0] == 6
    assert ask("book", comma.replace("BIBENQ/1/2", "BIBENQ/1/25") + "<!-- /XHLD/OPAC/BIBENQ/1/2 -->")[0] == 6
    for unlinked in (f"<!-- {link} -->", link.replace("href", "data-href"), link.replace('"/cgi', '"https://example.test/cgi')):
        assert ask("book", comma.replace(link, unlinked))[0] == 6, unlinked
    assert ask("book", comma.replace('"/cgi', f'"{cli.WCL_CATALOGUE}/cgi'))[0] == 0
    assert ask("book", comma.replace("BIBENQ/1/2", "BIBENQ/1/3") + stale)[0] == 2
    # A table of something else is not a list of copies.
    hours = "<table><tr><th>Library</th><th>Mon</th><th>Tue</th><th>Wed</th></tr><tr><td>Karori</td><td>9</td><td>9</td><td>9</td></tr></table>"
    assert ask("availability", comma, hours)[0] == 6
    assert ask("availability", comma, heads.format("Status/Desc") + "</table>")[0] == 6
    issues = heads.format("Holdings Summary") + "<tr><td>Central</td><td>Magazines</td><td>051</td><td>2019 to now</td></tr></table>"
    rc, payload, _, _ = ask("availability", comma, hours + copies + issues)
    text = json.dumps(payload)
    assert rc == 0 and text.count('"branch"') == 2 and '"status": "Available"' in text and '"issues_held": "2019 to now"' in text, payload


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
    test_blocked_libraries_are_labelled()
    test_sirsi_kotui_parsers_no_cross_row_leaks()
    test_wellington_tile_class_tokens_exact()
    test_hawk_probe_rows_through_transport()
    test_blank_or_maintenance_pages_are_not_answers_of_none()
    test_a_real_answer_of_none_still_counts()
    test_search_says_when_matches_are_left_out()
    test_a_library_that_did_not_answer_leaves_the_matches_unknown()
    test_wellington_pages_must_be_about_the_record()
    print("[PASS] nz-libraries fail-closed outage, allowlist/bounds, JSON challenge, and parser boundary tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
