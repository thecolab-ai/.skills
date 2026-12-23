#!/usr/bin/env python3
"""Offline image and rule checks, then one bounded live reading."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import tracemalloc
import urllib.error
import urllib.parse
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import boundary
import cli
import landsat
import sentinel

SKILL_DIR = Path(__file__).resolve().parents[1]
SCENES = json.loads((SKILL_DIR / "tests/fixtures/sentinel-scenes.json").read_text())["scenes"]
CLAMPED = next(s for s in SCENES if "20261213" in s["item"]["id"])
GOOD = next(s for s in SCENES if "20261118" in s["item"]["id"])

LANDSAT = json.loads((SKILL_DIR / "tests/fixtures/landsat-scenes.json").read_text())["scenes"]
CLEAR_L30, CLOUDY_L30 = LANDSAT


def tiff(values, bits, pixel, west, north, size=16, tile=16, packed=None, text=()):
    """A one-band deflate COG with horizontal differencing, like the source files.

    packed, when given, replaces every compressed tile. text holds extra (tag, kind, values) entries."""
    code = "B" if bits == 8 else "H"
    mask = (1 << bits) - 1
    blobs = []
    for ty in range(size // tile):
        for tx in range(size // tile):
            raw = b""
            for r in range(tile):
                line = [values(tx * tile + c, ty * tile + r) for c in range(tile)]
                raw += struct.pack(f"<{tile}{code}", *[(v - (line[i - 1] if i else 0)) & mask for i, v in enumerate(line)])
            blobs.append(zlib.compress(raw) if packed is None else packed)
    entries = [(256, "H", [size]), (257, "H", [size]), (258, "H", [bits]), (259, "H", [8]), (317, "H", [2]),
               (322, "H", [tile]), (323, "H", [tile]), (324, "I", [0] * len(blobs)), (325, "I", [len(b) for b in blobs]),
               (33550, "d", [pixel, pixel, 0]), (33922, "d", [0, 0, 0, west, north, 0]), *text]
    data_at = 8 + 2 + 12 * len(entries) + 4
    first_blob = data_at + sum(struct.calcsize(c) * len(v) for _, c, v in entries)
    offsets, at = [], first_blob
    for blob in blobs:
        offsets.append(at)
        at += len(blob)
    head, extra = struct.pack("<2sHIH", b"II", 42, 8, len(entries)), b""
    for tag, c, v in entries:
        packed = struct.pack(f"<{len(v)}{c}", *(offsets if tag == 324 else v))
        slot = packed.ljust(4, b"\0") if len(packed) <= 4 else struct.pack("<I", data_at + len(extra))
        extra += packed if len(packed) > 4 else b""
        head += struct.pack("<HHI", tag, {"B": 2, "H": 3, "I": 4, "d": 12}[c], len(v)) + slot
    return (head + b"\0" * 4 + extra).ljust(first_blob, b"\0") + b"".join(blobs)


def fixture_checks():
    passed = []

    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        passed.append(name)

    def fails(action, code, name):
        try:
            action()
        except sentinel.SourceError as exc:
            check(exc.code == code, name)
        except (cli.InputError, boundary.BoundaryError):
            check(code == 2, name)
        else:
            raise AssertionError(name)

    circle = lambda zone, south=True: boundary.circle(*sentinel.utm(171.75, -43.9, zone, south), 100)

    @contextlib.contextmanager
    def images(changes=None):
        """Serve the captured pixels in place of the image files."""
        bands = {}
        for scene in SCENES:
            for band in ("scl", "red", "nir"):
                bands[scene["item"]["assets"][band]["href"]] = list((changes or {}).get(band) or scene[band])

        class Fake:
            def __init__(self, url):
                self.data = bands[url]
                if isinstance(self.data[0], Exception):
                    raise self.data[0]

            def values(self, cells):
                return self.data[:len(cells)]
        with patch.object(sentinel, "Cog", Fake):
            yield

    scene = lambda source, **props: sentinel.describe(
        {**source["item"], "properties": {**source["item"]["properties"], **props}})

    # The scene that read 0.997 because its red pixels were clamped to almost nothing.
    naive = sorted((n - r) / (n + r) for r, n in zip(CLAMPED["red"], CLAMPED["nir"]))
    check(sentinel.median(naive) > .97, "the captured 13 December pixels do give the false high reading unguarded")
    with images():
        reason, record = sentinel.assess(scene(CLAMPED), circle, .8)
        check(reason == "clamped_to_zero" and "ndvi_median" not in record and record["near_zero_share"] > .5
              and record["clear_share"] == 1, "clamped scene is refused although its cloud mask is clear")
        reason, record = sentinel.assess(scene(GOOD), circle, .8)
        check(reason is None and record["ndvi_median"] == .869 and record["clear_share"] == 1 and record["nz_date"] == "2026-11-19",
              "good scene is read, and its UTC evening is the next New Zealand day")
        check(sentinel.assess(scene(GOOD, **{"earthsearch:boa_offset_applied": None}), circle, .8)[0] == "offset_unknown"
              and sentinel.assess(scene(GOOD, **{"earthsearch:boa_offset_applied": False}), circle, .8)[0] == "offset_unknown",
              "missing or unreliable offset flags are refused")
        fails(lambda: sentinel.assess(scene(GOOD), lambda z, s=True: boundary.circle(*sentinel.utm(171.75, -43.9, z), 12), .8), 2,
              "area with too few pixels is refused")
    flags = lambda version, flag: sentinel.offset({"baseline": version, "flag": flag})
    check((flags("05.13", True), flags("04.00", False), flags("02.14", False), flags("00.01", None), flags("04.00", None), flags(None, False))
          == (0, -1000, 0, 0, None, None), "offset rule for each processing version and flag")
    raised = {band: [v + 1000 for v in GOOD[band]] for band in ("red", "nir")}
    with images(raised):
        reason, record = sentinel.assess(scene(GOOD, **{"s2:processing_baseline": "04.00", "earthsearch:boa_offset_applied": False}), circle, .8)
        check(reason is None and record["ndvi_median"] == .869, "an image still carrying the offset gives the same greenness")

    # Cloud is judged inside the paddock, whatever the whole-image figure says.
    count = len(GOOD["scl"])
    with images({"scl": [9] * 100 + [4] * (count - 100)}):
        reason, record = sentinel.assess(scene(GOOD, **{"eo:cloud_cover": 0.0}), circle, .8)
        check(reason == "cloud_or_shadow" and "ndvi_median" not in record, "cloud over the paddock refuses a cloud-free image")
        check(sentinel.assess(scene(GOOD), circle, .6)[0] is None, "a lower clear share is the caller's explicit choice")
    with images():
        check(sentinel.assess(scene(GOOD, **{"eo:cloud_cover": 99.0}), circle, .8)[0] is None, "clear paddock is used in a cloudy image")
    for value, expected in ((0, "outside_image"), (6, "water"), (11, "snow_or_ice"), (7, "unclassified")):
        with images({"scl": [value] * count}):
            check(sentinel.assess(scene(GOOD), circle, .8)[0] == expected, f"scene class {value} is refused as {expected}")
    check(sentinel.greenness([0] * 50 + [300] * 50, [3000] * 100, 0)[0] == "missing_pixels", "empty pixels are not greenness")
    check(sentinel.greenness([20] * 100, [3000] * 100, 0)[0] == "implausibly_high", "a uniform impossible reading is refused")

    # Repeats, ordering, caps and unreadable files.
    older = copy.deepcopy(GOOD["item"])
    older["id"] = "S2B_59GNM_20261118_1_L2A"
    older["properties"]["s2:processing_baseline"] = "04.00"
    beside = copy.deepcopy(GOOD["item"])
    beside["id"], beside["properties"]["grid:code"] = "S2B_59GMM_20261118_0_L2A", "MGRS-59GMM"
    groups = sentinel.passes([older, GOOD["item"], CLAMPED["item"], beside])
    check([len(g) for g in groups] == [1, 2] and "20261213" in groups[0][0]["id"] and all(s["baseline"] == "05.13" for g in groups for s in g),
          "passes run newest first, with one processing version per tile")
    with images():
        full = sentinel.scan(groups, circle, .8, 1, 40)
        check(full["status"] == "clear" and len(full["readings"]) == 1 and full["refused"][0]["reason"] == "clamped_to_zero",
              "latest skips the clamped scene and takes one reading from a repeated date")
        check(sentinel.scan(groups, circle, .8, 1, 1)["status"] == "partial", "stopping at the image cap is partial, not no clear image")
        check(sentinel.scan(groups[:1], circle, .8, 1, 40)["status"] == "no_usable_image", "a clear but faulty view is not called cloudy")
    check(sentinel.scan([], circle, .8, 1, 40)["status"] == "no_images", "an empty catalogue answer has its own status")
    with images({"scl": [9] * count}):
        check(sentinel.scan(groups, circle, .8, 1, 40)["status"] == "no_clear_image", "cloud on every date is a normal answer")
    with images({"scl": [sentinel.SourceError("network error: down", 5)]}):
        fails(lambda: sentinel.scan(groups, circle, .8, 1, 40), 5, "unreadable image files are an outage, not cloud")
    # What the image host said must survive: 403 is a block, 429 has a wait, 503 and no connection are outages.
    def host_says(status, retry_after=None):
        reply = {"Retry-After": retry_after} if retry_after else {}
        failure = urllib.error.HTTPError("https://example.test", status, "no", reply, None) if status else urllib.error.URLError("refused")

        class Opener:
            def open(self, request, timeout=None):
                raise failure
        return patch.object(sentinel.nzfetch.urllib.request, "build_opener", lambda *_: Opener())
    for status, wait, code in ((403, None, 4), (429, "120", 4), (503, None, 5), (None, None, 5)):
        with patch.dict(os.environ), host_says(status, wait):
            os.environ.pop("FETCH_PROXY", None)
            try:
                sentinel.scan(groups, circle, .8, 1, 40)
                check(False, f"image host reply {status} is an error")
            except sentinel.SourceError as exc:
                check((exc.code, exc.retry_after) == (code, wait) and sentinel.IMAGE_HOST in str(exc), f"image host reply {status} keeps its cause and address")
    # Regression: a 429 followed by a proxy's 403 came back as a plain block, so the scan went on asking.
    for kind in (sentinel.nzfetch.Blocked, sentinel.nzfetch.FetchError):
        for wait in ("120", None):
            failure = kind("HTTP 403")
            failure.retry_after = wait
            try:
                sentinel._fetch(Mock(side_effect=failure), "https://example.test/a.tif")
            except sentinel.SourceError as exc:
                check(exc.limited == bool(wait), "any reply that asks for a wait stops the scan, and no other does")
    # Regression: one missing pixel of a large paddock rounded to a share of 0, so the tile counted as showing all of it.
    with images({"scl": [0] + [9] * (count - 1)}):
        verdict = sentinel.assess(scene(GOOD), circle, .8)
        check(verdict[1]["pixels_outside_image"] == 1 and sentinel.off_image(verdict) == 1 / verdict[1]["pixels"], "one missing pixel is counted")
    # Regression: a rate limit that named no wait, then a 404 on the retry, read as an ordinary unreadable file.
    failure = sentinel.nzfetch.FetchError("HTTP 404 from x")
    failure.asked_to_wait = True
    try:
        sentinel._fetch(Mock(side_effect=failure), "https://example.test/a.tif")
        check(False, "a failed fetch is an error")
    except sentinel.SourceError as exc:
        check(exc.limited and exc.retry_after is None and "fewer requests" in str(exc), "a rate limit without a wait stops the scan and is named")

    def unread(name, code, wait=None):
        url = f"https://example.test/{name}"
        return sentinel.Unreadable({"image": name}, sentinel.SourceError(f"network error: {name} failed", code, wait, url=url))

    blocked, down = unread("blocked.tif", 4), unread("down.tif", 5, "90")
    with patch.object(sentinel, "assess", side_effect=[blocked, ("outside_image", {"pixels": 9, "pixels_outside_image": 9})]):
        fails(lambda: sentinel.scan(groups[1:], circle, .8, 1, 40), 4, "a neighbour that misses the paddock does not hide a block")
    # Regression: cloud over the part of the paddock one tile shows hid that the other tile could not be read.
    def cloud(off):
        return "cloud_or_shadow", {"pixels": 10000, "pixels_outside_image": round(off * 10000), "ground_shares": {"cloud_or_shadow": 1 - off, "outside_image": round(off, 4)}}
    clear = (None, {"nz_date": "2026-11-18"})
    for order, want in (([down, cloud(.3)], None), ([cloud(.3), down], None), ([cloud(.0001), down], None), ([down, cloud(.0001)], None), ([down, cloud(0)], "no_clear_image"), ([cloud(0)], "no_clear_image"),
                        ([cloud(.3), clear], "clear"), ([down, clear], "clear"), ([cloud(.6), cloud(.4)], "no_clear_image")):
        with patch.object(sentinel, "assess", side_effect=order):
            if want is None:
                fails(lambda: sentinel.scan(groups[1:], circle, .8, 1, 40), 5, "a cloudy neighbour that shows part of the paddock does not hide an unreadable tile")
            else:
                got = sentinel.scan(groups[1:], circle, .8, 1, 40)
                check(got["status"] == want and all(r["ground_shares"]["outside_image"] in (0, .4) for r in got["refused"]), f"two tiles of one pass: {want}")
    # Regression: the answer depended on which tile of the pass was asked first.
    for order in ([blocked, down], [down, blocked]):
        with patch.object(sentinel, "assess", side_effect=order):
            try:
                sentinel.scan(groups[1:], circle, .8, 1, 40)
                check(False, "two unreadable tiles are an error")
            except sentinel.SourceError as exc:
                check((exc.code, exc.retry_after, exc.meta["source_url"]) == (4, "90", "https://example.test/blocked.tif")
                      and [row["image"] for row in exc.meta["could_not_read"]] == ["blocked.tif", "down.tif"],
                      "both unreadable tiles are reported, the same in either order")
    with images({"scl": [sentinel.SourceError("network error: rate limited", 4, "30", limited=True)]}):
        fails(lambda: sentinel.scan(groups, circle, .8, 1, 40), 4, "rate limiting stops the run")
    with patch.object(sentinel, "assess", return_value=("outside_image", {"pixels": 9, "pixels_outside_image": 9})) as assessed:
        capped = sentinel.scan(groups[1:], circle, .8, 1, 1)
        check(assessed.call_count == 1 and capped["status"] == "partial" and capped["passes_unchecked"] == 1,
              "the image cap holds inside a pass, and a pass cut short is not counted as checked")

    # The search must return every page.
    def page(items, matched, more):
        links = [{"rel": "next", "body": {"next": "token"}}] if more else []
        return {"features": items, "numberMatched": matched, "links": links}
    with patch.object(sentinel.nzfetch, "fetch_json", side_effect=[page([1], 2, True), page([2], 2, False)]) as call:
        check(sentinel.search(171, -43, "a", "b") == [1, 2] and json.loads(call.call_args.kwargs["data"]) == {"next": "token"}, "search follows the next page")
    with patch.object(sentinel.nzfetch, "fetch_json", return_value=page([1], 9, False)):
        fails(lambda: sentinel.search(171, -43, "a", "b"), 6, "a short page set is an error")
    with patch.object(sentinel.nzfetch, "fetch_json", return_value={"message": "changed"}):
        fails(lambda: sentinel.search(171, -43, "a", "b"), 6, "a changed search response is an error")
    with patch.object(sentinel.nzfetch, "fetch_json", side_effect=sentinel.nzfetch.Blocked("blocked")):
        fails(lambda: sentinel.search(171, -43, "a", "b"), 4, "a blocked search is an error")
    moved = copy.deepcopy(GOOD["item"])
    moved["assets"]["red"]["href"] = "https://elsewhere.example/B04.tif"
    fails(lambda: sentinel.describe(moved), 6, "image files on another host are refused")

    # The image reader, on synthetic files with known pixels.
    def served(body):
        return patch.object(sentinel, "fetch_range", side_effect=lambda url, start, length: body[start:start + length])
    fine = tiff(lambda c, r: 60000 + 100 * r + c, 16, 10, 500000, 5200000, size=32)
    with served(fine):
        got = sentinel.Cog("u").values([(50000, 519999), (50017, 519999 - 20), (49999, 519999), (50032, 519999)])
        check(got == [60000, 62017, 0, 0], "16-bit differenced tiles decode, and cells off the image are empty")
    with served(tiff(lambda c, r: r * 16 + c, 8, 20, 500000, 5200000)):
        check(sentinel.Cog("u").values([(50000, 519999), (50003, 519999), (50000, 519997)]) == [0, 1, 16], "20 m classes are matched to 10 m pixels")
    with served(fine[:-3]):
        fails(lambda: sentinel.Cog("u").values([(50031, 519999 - 31)]), 5, "a truncated image tile is an error")
    with served(fine[:-20] + b"\0" * 20):
        fails(lambda: sentinel.Cog("u").values([(50031, 519999 - 31)]), 6, "a corrupt image tile is an error")
    with served(b"<html>"):
        fails(lambda: sentinel.Cog("u"), 6, "a web page in place of an image is an error")
    # Regression: a corrupt tile was decompressed in full before its size was checked.
    swollen = tiff(lambda c, r: 0, 16, 10, 500000, 5200000, packed=zlib.compress(b"\0" * (48 << 20), 9))
    tracemalloc.start()
    try:
        with served(swollen):
            fails(lambda: sentinel.Cog("u").values([(50000, 519999)]), 6, "an oversized image tile is refused")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    check(peak < 8 << 20, f"an oversized image tile is refused without decoding it all (peak {peak} bytes)")
    with served(tiff(lambda c, r: 0, 16, 10, 500000, 5200000, tile=2048)):
        fails(lambda: sentinel.Cog("u"), 6, "a tile larger than the source uses is refused before reading it")

    # Commands.
    for arguments in (["latest", "--lon", "-43.9", "--lat", "171.75"], ["latest", "--lon", "171"], ["latest", "--lon", "171", "--lat", "-43", "--boundary", "x"],
                      ["history", "--lon", "171", "--lat", "-43", "--from", "2026-02-01", "--to", "2026-01-01"],
                      ["history", "--lon", "171", "--lat", "-43", "--from", "2020-01-01", "--to", "2025-01-01"],
                      ["latest", "--lon", "171", "--lat", "-43", "--to", "2999-01-01"], ["latest", "--lon", "171", "--lat", "-43", "--min-clear", "0"]):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            check(cli.main(arguments) == 2, "bad input refused: " + " ".join(arguments))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "farm.geojson"
        path.write_text(json.dumps({"type": "Polygon", "coordinates": [[[171, -43], [171.1, -43], [171.1, -43.1], [171, -43.1], [171, -43]]]}))
        with contextlib.redirect_stderr(io.StringIO()):
            check(cli.main(["latest", "--boundary", str(path)]) == 2, "area over 1,000 ha refused before any request")
    check(cli.same_day(date(2024, 2, 29), 2023) == date(2023, 2, 28), "leap day maps to 28 February")
    asked = []

    def fake_search(lon, lat, start, end):
        asked.append((start, end))
        return [GOOD["item"], CLAMPED["item"]] if start.startswith("2026") else []
    out = io.StringIO()
    with images(), patch.object(sentinel, "search", side_effect=fake_search), contextlib.redirect_stdout(out):
        code = cli.main(["compare-years", "--lon", "171.75", "--lat", "-43.9", "--to", "2026-12-15", "--years", "2", "--json"])
    result = json.loads(out.getvalue())
    check(code == 0 and [r["status"] for r in result["results"]] == ["clear", "no_images", "no_images"] and result["results"][1]["ndvi"] is None,
          "years without images stay empty rather than zero")
    check(asked[0] == ("2026-11-17T11:00:00Z", "2026-12-15T10:59:59Z") and asked[1][0].startswith("2025-11-17"), "New Zealand days are searched, in the same weeks each year")
    # Regression: one year that could not be read threw away the years that could.
    def years(broken, *extra):
        def search(lon, lat, start, end):
            if start[:4] in broken:
                raise sentinel.SourceError("network error: catalogue down", 5, "60", url=sentinel.SEARCH_URL)
            return [GOOD["item"], CLAMPED["item"]] if start.startswith("2026") else []
        out, err = io.StringIO(), io.StringIO()
        with images(), patch.object(sentinel, "search", side_effect=search), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["compare-years", "--lon", "171.75", "--lat", "-43.9", "--to", "2026-12-15", "--years", "2", *extra])
        return code, out.getvalue(), err.getvalue()
    code, out, _ = years({"2025"}, "--json")
    part = json.loads(out)
    check(code == 0 and part["meta"]["partial"] and [r["status"] for r in part["results"]] == ["clear", "could_not_check", "no_images"]
          and part["results"][1]["error"]["retry_after"] == "60", "a year that could not be read is a named gap beside the others")
    code, out, _ = years({"2025"})
    check(code == 0 and "COULD NOT CHECK" in out and "retry after: 60" in out, "the text answer shows the missing year and its wait")
    code, out, _ = years({"2024", "2025", "2026"}, "--json")
    check(code == 5 and json.loads(out)["error"]["retry_after"] == "60" and len(json.loads(out)["meta"]["years_not_checked"]) == 3,
          "no year readable is an error, not three empty years")
    check("retry after: 60" in years({"2024", "2025", "2026"})[2], "a text error shows the wait")

    # Regression: one file served whole instead of in part threw away every year,
    # and a year with a reading hid the passes that could not be read.
    def changed(lon, lat, start, end):
        if start.startswith("2025"):
            raise sentinel.SourceError("Source returned more data than asked for: x", 6, url="https://example.test/x")
        return [GOOD["item"]] if start.startswith("2026") else []
    assessed = sentinel.assess

    def missed(scene, *rest):
        if scene["id"] == CLAMPED["item"]["id"]:
            raise sentinel.Unreadable({"image": scene["id"], "nz_date": "2026-12-14"}, sentinel.SourceError("network error: down", 5))
        return assessed(scene, *rest)
    for search, judge, wanted, words in ((changed, assessed, "could_not_check", "COULD NOT CHECK"),
                                         (fake_search, missed, "no_images", "miss clear views: 1 satellite pass(es)")):
        texts = []
        for extra in (["--json"], []):
            out = io.StringIO()
            with images(), patch.object(sentinel, "search", side_effect=search), patch.object(sentinel, "assess", side_effect=judge), \
                    contextlib.redirect_stdout(out):
                code = cli.main(["compare-years", "--lon", "171.75", "--lat", "-43.9", "--to", "2026-12-15", "--years", "1", *extra])
            check(code == 0, "an incomplete comparison is still an answer")
            texts.append(out.getvalue())
        part = json.loads(texts[0])
        check(part["meta"]["partial"] and part["results"][0]["ndvi"] is not None and part["results"][1]["status"] == wanted,
              "the comparison says it is partial")
        check(words in texts[1], "the text says so too")

    # Regression: these answers looked complete, or lost the wait or the readings already made.
    def ask(judge, *argv):
        texts = []
        for extra in (["--json"], []):
            out, err = io.StringIO(), io.StringIO()
            with images(), patch.object(sentinel, "search", side_effect=fake_search), patch.object(sentinel, "assess", side_effect=judge), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                check(cli.main([argv[0], "--lon", "171.75", "--lat", "-43.9", *argv[1:], *extra]) == 0, f"{argv[0]} still answers")
            texts.append(out.getvalue())
        return json.loads(texts[0]), texts[1]
    until = ("--to", "2026-12-15")
    data, text = ask(assessed, "latest", *until)
    check("1 clear pass(es) had unusable pixel values" in text and "may not be the latest" in data["meta"]["warning"], "latest says a newer clear pass was unusable")
    data, text = ask(assessed, "compare-years", *until, "--years", "1")
    check(data["meta"]["partial"] and "INCOMPLETE" in text and "unusable pixel values" in text, "a year with an unusable clear pass is incomplete")

    def waits(scene, *rest):
        if scene["id"] == CLAMPED["item"]["id"]:
            raise sentinel.Unreadable({"image": scene["id"], "nz_date": "2026-12-14"}, sentinel.SourceError("network error: down", 5, "417"))
        return assessed(scene, *rest)
    for argv in (("latest", *until), ("history", "--from", "2026-11-01", *until), ("compare-years", *until, "--years", "1")):
        check("retry after: 417" in ask(waits, *argv)[1], f"{argv[0]} shows the wait beside a partial answer")

    def limited_after_one(scene, *rest):
        if scene["id"] == GOOD["item"]["id"]:
            raise sentinel.SourceError("network error: rate limited", 4, "417", limited=True)
        return None, {**assessed(sentinel.describe(GOOD["item"]), *rest)[1], "image": scene["id"]}
    data, text = ask(limited_after_one, "history", "--from", "2026-11-01", *until)
    check(len(data["results"]) == 1 and data["meta"]["passes_unchecked"] == 1 and data["meta"]["truncated"]
          and "asked us to stop" in text and "retry after: 417" in text, "readings made before a 429 are kept")
    data, text = ask(limited_after_one, "compare-years", *until, "--years", "1")
    check(data["meta"]["partial"] and data["results"][0]["ndvi"] is not None and data["results"][1]["status"] == "could_not_check"
          and data["results"][1]["error"]["retry_after"] == "417" and "retry after: 417" in text, "later years are not asked for after a 429")
    one = lambda scene, *rest: (None, {**assessed(sentinel.describe(GOOD["item"]), *rest)[1], "image": scene["id"]})
    data, text = ask(one, "compare-years", *until, "--years", "1", "--max-images", "1")
    check(data["meta"]["partial"] and "--max-images cap was reached" in text, "a year cut short by the image cap says so")
    data, text = ask(one, "compare-years", *until, "--years", "1", "--limit", "1")
    check(not data["meta"]["partial"] and "INCOMPLETE" not in text, "stopping at the readings asked for is complete")
    landsat_checks(check, fails, circle, images)
    text = json.dumps(result)
    check("2026" in result["meta"]["attribution"] and "kg" not in text, "attribution is given and nothing is converted to feed")
    return passed


def landsat_checks(check, fails, circle, images):
    """Landsat 8 and 9 from HLS files, alone and beside Sentinel-2."""
    pixels = {}

    class Fake:
        empty = -9999

        def __init__(self, url):
            self.data = pixels[url]
            if isinstance(self.data, Exception):
                raise self.data

        def values(self, cells):
            return self.data[:len(cells)]

    @contextlib.contextmanager
    def files(**changes):
        for scene in LANDSAT:
            for band, asset in (("mask", "Fmask"), ("red", "B04"), ("nir", "B05")):
                pixels[scene["item"]["assets"][asset]["href"]] = changes.get(band) or scene[band]
        with images(), patch.object(landsat, "Cog", Fake):
            yield

    clear, count = landsat.describe(CLEAR_L30["item"]), len(CLEAR_L30["mask"])
    with files():
        reason, record = landsat.assess(clear, circle, .8)
        check(reason is None and record["ndvi_median"] == .816 and (record["pixels"], record["pixels_used"], record["pixel_size_m"]) == (21, 21, 30)
              and record["satellite"] == "landsat-9" and record["nz_date"] == "2026-12-11", "the clear Landsat scene is read from whole 30 m pixels")
        reason, record = landsat.assess(landsat.describe(CLOUDY_L30["item"]), circle, .8)
        check(reason == "cloud_or_shadow" and "ndvi_median" not in record and record["pixels_masked"] == 21, "the cloudy Landsat scene is refused")
    # High aerosol (bits 6 and 7) sits beside each flag and must not hide it, nor refuse dry ground by itself.
    for bits, expected in ((1, "cloud_or_shadow"), (2, "cloud_or_shadow"), (4, "next_to_cloud"), (8, "cloud_or_shadow"), (16, "snow_or_ice"), (32, "water")):
        with files(mask=[bits | 192] * count):
            check(landsat.assess(clear, circle, .8)[0] == expected, f"mask value {bits} is refused as {expected}")
    with files(mask=[255] * count):
        check(landsat.assess(clear, circle, .8)[0] == "outside_image", "pixels without an image are not cloud")
    with files(mask=[192] * 7 + [64] * 14):
        reason, record = landsat.assess(clear, circle, .8)
        check(reason is None and record["ndvi_median"] == .816 and record["high_aerosol_share"] == .3333, "high aerosol is reported, not masked")
    with files(red=[-9999] * 5 + CLEAR_L30["red"][5:]):
        check(landsat.assess(clear, circle, .8)[0] == "missing_pixels", "the no-data value is never a reflectance")
    with files(red=[0] * 3 + CLEAR_L30["red"][3:]):
        check(landsat.assess(clear, circle, .8)[0] == "clamped_to_zero", "zero is a value here, and faulty zeros are refused")
    with files(red=[20] * count):
        check(landsat.assess(clear, circle, .8)[0] == "implausibly_high", "an impossible Landsat reading is refused")

    # Whole pixels, against a slow check of many points per pixel.
    shape = [[[(3, 4), (301, 40), (280, 290), (150, 200), (20, 270), (3, 4)], [(100, 100), (110, 100), (110, 110), (100, 110), (100, 100)]]]
    inside = lambda x, y: any(a < x < b for a, b in boundary.spans(shape, y))
    slow = {(c, r) for c in range(-1, 12) for r in range(-1, 12) if all(inside(c * 30 + i + .01, r * 30 + j + .01) for i in range(30) for j in range(30))}
    check(slow and set(boundary.whole_cells(shape, 30)) == slow, "whole pixels leave out every pixel an edge or hole touches")
    check(len(boundary.whole_cells([[[(0, 0), (90, 0), (90, 60), (0, 60), (0, 0)]]], 30)) == 6, "an edge along the grid removes nothing")

    # The image reader: signed values on a grid with negative northings.
    def hls(values, north=-4800000, nodata=b"-9999\0", offset=b'<Item name="add_offset">0.0</Item>\0', sign=2):
        return tiff(values, 16, 30, 499980, north, text=[(339, "H", [sign]), (42112, "B", list(offset)), (42113, "B", list(nodata))])
    served = lambda body: patch.object(landsat, "fetch_range", side_effect=lambda url, start, length: body[start:start + length])
    top = (16666, -160001)
    with served(hls(lambda c, r: -50 + 100 * r + c)):
        check(landsat.Cog("u").values([top, (16669, -160003), (16665, -160001)]) == [-50, 153, -9999], "signed Landsat values decode, and cells off the image hold no data")
    for name, changes in (("positive northings", {"north": 5200000 - 5200000 % 30}), ("another no-data value", {"nodata": b"0\0"}),
                          ("an added offset", {"offset": b'<Item name="add_offset">-0.1</Item>\0'}), ("unsigned values", {"sign": 1})):
        with served(hls(lambda c, r: 1, **changes)):
            fails(lambda: landsat.Cog("u"), 6, f"a Landsat file with {name} is refused")
    # The catalogue calls some Chatham Islands images south zone although their northings are negative too.
    asked = []
    south = copy.deepcopy(CLEAR_L30["item"])
    south["properties"]["proj:code"] = "EPSG:32759"
    landsat.assess(landsat.describe(south),
                   lambda zone, is_south=True: asked.append((zone, is_south)) or [[[(0, 0), (1, 0), (0, 1), (0, 0)]]], .8)
    check(asked == [(59, False)], "the grid in the file decides the northings, not the catalogue's zone label")
    for change in ({"platform": "landsat-7"}, {"datetime": "2026-12-10T22:14:01"}, {"proj:code": None}):
        fails(lambda: landsat.describe({**CLEAR_L30["item"], "properties": {**CLEAR_L30["item"]["properties"], **change}}), 6, f"unexpected record refused: {change}")
    elsewhere = copy.deepcopy(CLEAR_L30["item"])
    elsewhere["assets"]["B04"]["href"] = "https://elsewhere.example/B04.tif"
    fails(lambda: landsat.describe(elsewhere), 6, "Landsat files on another host are refused")

    # One pass on four overlapping map tiles is one reading.
    tiles = []
    for tile, time in (("T59GQP", "T220727"), ("T59GQQ", "T220703"), ("T60GTV", "T220703"), ("T60GTU", "T220727")):
        tiles.append({**CLEAR_L30["item"], "id": f"HLS.L30.{tile}.2026344{time}.v2.0"})
    with files():
        got = sentinel.scan(landsat.passes(tiles), circle, .8, 12, 40)
        check(len(got["readings"]) == 1 and got["images_checked"] == 1, "overlapping tiles of one pass are counted once")

    # The access token: renewed when refused or old, and never shown.
    class Store:
        def __init__(self, *outcomes):
            self.outcomes, self.tokens, self.urls = list(outcomes), 0, []

        def json(self, url, **_):
            self.tokens += 1
            return {"token": f"sig=HIDDEN{self.tokens}", "msft:expiry": "2999-01-01T00:00:00Z"}

        def bytes(self, url, **_):
            self.urls.append(url)
            outcome = self.outcomes.pop(0)
            if outcome:
                raise outcome(f"blocked by {url} after 3 tries")
            return b"data", "", url

    def store(*outcomes):
        landsat._token.clear()
        fake = Store(*outcomes)
        return fake, patch.multiple(landsat.nzfetch, fetch_json=fake.json, fetch_bytes=fake.bytes)
    blocked, limited = landsat.nzfetch.Blocked, landsat.nzfetch.RateLimited
    fake, patched = store(None, None, blocked, None)
    with patched:
        landsat.fetch_range("https://example.test/a.tif", 0, 4), landsat.fetch_range("https://example.test/a.tif", 0, 4)
        check(fake.tokens == 1, "one token serves many reads")
        check(landsat.fetch_range("https://example.test/a.tif", 0, 4) == b"data" and fake.urls[-1].endswith("HIDDEN2"), "a refused token is renewed once")
        landsat._token["until"] = landsat.datetime(2020, 1, 1, tzinfo=landsat.timezone.utc)
        landsat.token()
        check(fake.tokens == 3, "an old token is renewed before use")
    for outcomes, reads in (((blocked, blocked), 2), ((limited,), 1), ((landsat.nzfetch.FetchError,), 1)):
        fake, patched = store(*outcomes)
        with patched:
            try:
                landsat.fetch_range("https://example.test/a.tif", 0, 4)
                check(False, "a refused image is an error")
            except sentinel.SourceError as exc:
                check("HIDDEN" not in str(exc) + json.dumps(exc.meta) and "a.tif" in str(exc) and len(fake.urls) == reads,
                      "errors name the file without its token, and a request to wait is not repeated")
    landsat._token.clear()
    for reply in ({}, {"token": "x", "msft:expiry": "soon"}, {"token": "x", "msft:expiry": "2999-01-01T00:00:00"}):
        with patch.object(landsat.nzfetch, "fetch_json", return_value=reply):
            fails(landsat.token, 6, "a changed token reply is an error")

    # The search has no total, so it runs until there is no next page.
    page = lambda items, more: {"features": items, "links": [{"rel": "next", "body": {"token": "t"}}] if more else []}
    with patch.object(landsat.nzfetch, "fetch_json", side_effect=[page([1], True), page([2], False)]):
        check(landsat.search(171, -43, "a", "b") == [1, 2], "the Landsat search follows the next page")
    with patch.object(landsat.nzfetch, "fetch_json", return_value=page([1], True)):
        fails(lambda: landsat.search(171, -43, "a", "b"), 6, "a search that never ends is an error, not a short answer")

    def entry(acquired_at, platform="landsat-8", name=None, cloud="3"):
        """A record in the form of NASA's index."""
        moment = datetime.fromisoformat(acquired_at.replace("Z", "+00:00"))
        return {"umm": {"GranuleUR": name or f"HLS.L30.T59GNM.{moment:%Y%jT%H%M%S}.v2.0", "Platforms": [{"ShortName": platform.upper()}],
                        "TemporalExtent": {"RangeDateTime": {"BeginningDateTime": acquired_at}}, "AdditionalAttributes": [{"Name": "CLOUD_COVERAGE", "Values": [cloud]}]}}
    listed = lambda *entries: {"hits": len(entries), "items": list(entries)}

    # Both sources together.
    index_calls = []

    def ask(*argv, first=None, second=None, code=0, judge=landsat.assess, listing=(), scenes=(CLEAR_L30["item"], CLOUDY_L30["item"])):
        """NASA's index lists every image held, and listing besides. An exception in its place is what the index request raises."""
        def index(url, *, data, **_):
            index_calls.append(url)
            start, end = dict(urllib.parse.parse_qsl(data.decode()))["temporal"].split(",")
            if url != landsat.INDEX_URL or isinstance(listing, Exception):
                raise listing
            known = [entry(i["properties"]["datetime"], i["properties"]["platform"], i["id"]) for i in scenes]
            return listed(*[e for e in [*known, *listing] if start <= e["umm"]["TemporalExtent"]["RangeDateTime"]["BeginningDateTime"] <= end])

        def searched(items, error):
            return Mock(side_effect=error) if error else Mock(side_effect=lambda lon, lat, start, end: items if start.startswith("2026") else [])
        one = searched([GOOD["item"], CLAMPED["item"]], first)
        two = searched(list(scenes), second)
        texts = []
        for extra in (["--json"], []):
            out, err = io.StringIO(), io.StringIO()
            with files(), patch.object(sentinel, "search", one), patch.object(landsat, "search", two), patch.object(landsat, "assess", judge), \
                    patch.object(landsat.nzfetch, "fetch_json", side_effect=index), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                got = cli.main([argv[0], "--lon", "171.75", "--lat", "-43.9", *argv[1:], *extra])
            check(got == code, f"exit {code} for {argv} {extra}")
            texts.append(out.getvalue() + err.getvalue())
        return json.loads(texts[0]), texts[1], two.call_count
    until, both = ("--to", "2026-12-20"), ("--source", "all")
    data, text, calls = ask("latest", *until)
    check(calls == 0 and data["results"][0]["image"] == GOOD["item"]["id"] and data["meta"]["source"] == "sentinel-2" and "--source all" in data["meta"]["hint"],
          "without --source only Sentinel-2 is asked, and the answer points to Landsat")
    data, text, _ = ask("latest", *until, *both)
    row = data["results"][0]
    check(len(data["results"]) == 1 and row["ndvi_median"] == .816 and "NASA" in row["publisher"] and "NASA" in data["meta"]["attribution"]
          and "landsat-9, 21 pixels of 30 m" in text, "with both, the newer Landsat view is the latest and carries its own source")
    data, text, _ = ask("history", "--from", "2026-11-10", *until, *both)
    check([(r["satellite"][:8], r["pixel_size_m"]) for r in data["results"]] == [("landsat-", 30), ("sentinel", 10)]
          and "Copernicus" in data["meta"]["attribution"] and "HLSL30" in data["meta"]["attribution"], "history labels each reading by satellite and pixel size")
    data, text, _ = ask("compare-years", *until, "--days", "40", "--years", "1", *both)
    check([(r["source"], r["year"], r["ndvi"]) for r in data["results"]] == [("sentinel-2", 2026, .869), ("sentinel-2", 2025, None), ("landsat", 2026, .816), ("landsat", 2025, None)]
          and all(len({x["pixel_size_m"] for x in r["readings"]}) < 2 for r in data["results"]) and "only with itself" in data["meta"]["comparison"],
          "years are compared within one satellite, never across")
    down = sentinel.SourceError("network error: down", 5, "60", url="https://example.test")
    data, text, _ = ask("latest", *until, *both, second=down)
    check(data["results"][0]["ndvi_median"] == .869 and "Landsat could not be searched" in data["meta"]["warning"] and "retry after: 60" in text,
          "Sentinel-2 still answers when Landsat is down, and says so")
    data, text, _ = ask("latest", "--to", "2026-12-20", *both, first=down, judge=lambda *_: ("cloud_or_shadow", {"pixels": 21, "nz_date": "2026-12-19", "image": "x"}))
    check(data["results"] == [] and data["meta"]["status"] == "partial" and "Sentinel-2 could not be searched" in text, "no view from one source is partial when the other was down")
    data, _, _ = ask("latest", *until, *both, first=down, second=down, code=5)
    check(len(data["meta"]["sources_not_searched"]) == 2 and data["error"]["retry_after"] == "60", "both sources down is an error")
    data, _, _ = ask("latest", *until, "--source", "landsat", second=down, code=5)
    check("NASA" in data["meta"]["publisher"], "a Landsat failure names the Landsat source")
    data, text, _ = ask("compare-years", *until, "--days", "40", "--years", "1", *both, second=down)
    check(data["meta"]["partial"] and [r["status"] for r in data["results"]][2:] == ["could_not_check"] * 2 and data["results"][0]["ndvi"] == .869,
          "one source down leaves the other's years")
    slow = Mock(side_effect=sentinel.SourceError("network error: rate limited", 4, "417", limited=True))
    data, text, _ = ask("history", "--from", "2026-11-10", *until, *both, judge=slow)
    check(slow.call_count == 2 and [r["ndvi_median"] for r in data["results"]] == [.869] and data["meta"]["truncated"]
          and "some Landsat pass(es)" in text and "retry after: 417" in text, "a rate limit on Landsat stops Landsat only")
    # Small areas.
    data, _, calls = ask("latest", *until, "--source", "landsat", "--radius", "40", code=2)
    check(calls == 0 and "whole Landsat pixels" in data["error"]["message"], "too few whole Landsat pixels is refused before any request")
    data, text, calls = ask("latest", *until, *both, "--radius", "40")
    check(calls == 0 and data["results"][0]["ndvi_median"] and data["meta"]["sources_skipped"][0]["reason"] == "too_few_whole_pixels" and "Landsat not used" in text,
          "a small area is still answered from Sentinel-2, and says why Landsat was left out")
    data, text, _ = ask("latest", *until, "--radius", "40")
    check("hint" not in data["meta"], "a small area is not pointed to Landsat")
    ask("history", "--from", "2019-12-01", "--to", "2020-02-01", "--source", "landsat", code=2)
    data, _, calls = ask("history", "--from", "2019-01-01", "--to", "2019-02-01", *both)
    check(calls == 0 and data["meta"]["sources_skipped"][0]["reason"] == "before_catalogue", "years before the Landsat catalogue are named, not silently empty")

    # Microsoft's copy has holes. Regression: a pass it lacks was never mentioned and the answer looked complete.
    only, season = ("--source", "landsat"), ("history", "--from", "2026-11-10", *until)
    for argv in (season, ("latest", *until)):
        data, text, _ = ask(*argv, *only)
        meta = data["meta"]
        check((meta["status"], meta["partial"], meta["passes_not_held"], meta["pass_index"]["status"]) == ("clear", False, [], "none_missing")
              and "INCOMPLETE" not in text and "not checked" not in text and "NASA Common Metadata Repository" in text and "cmr.earthdata" in meta["checked_against"]["source_url"],
              "a period with no Landsat pass missing stays complete, and names the index")
    index_calls.clear()
    data, text, _ = ask(*season)
    check(not index_calls and not {"partial", "pass_index", "passes_not_held", "checked_against"} & data["meta"].keys() and "NASA" not in text, "Sentinel-2 alone does not ask NASA's index, and its answer is unchanged")
    lost = [entry("2026-12-14T22:01:00Z", "landsat-9", cloud="0"), entry("2026-11-20T22:14:00Z")]
    with patch.object(landsat, "DELIVERY", timedelta(days=-9999)):  # as if long ago
        data, text, _ = ask(*season, *only, listing=lost)
        meta = data["meta"]
        check([(m["nz_date"], m["satellite"], m["reason"], m["whole_image_cloud_percent"]) for m in meta["passes_not_held"]]
              == [("2026-12-15", "landsat-9", "not_in_microsoft_copy", 0), ("2026-11-21", "landsat-8", "not_in_microsoft_copy", 3)]
              and (meta["status"], meta["partial"], len(data["results"])) == ("partial", True, 1) and "2 Landsat pass(es) that NASA lists are missing" in meta["warning"], "history names each pass the copy lacks, and is partial")
        check("not checked: 2026-12-15  landsat-9  NASA lists it" in text and "INCOMPLETE" in text, "the text names them too")
        for chosen in (only, both):
            data, text, _ = ask("latest", *until, *chosen, listing=lost)
            check([m["nz_date"] for m in data["meta"]["passes_not_held"]] == ["2026-12-15"] and data["meta"]["status"] == "partial" and data["results"][0]["nz_date"] == "2026-12-11"
                  and "A newer pass exists that could not be read" in data["meta"]["warning"] and data["meta"]["warning"] in text, "latest names only the newer pass it lacks, and says it exists")
        data, text, _ = ask("latest", *until, *only, listing=lost[1:])
        check(data["meta"]["status"] == "clear" and not data["meta"]["partial"] and "warning" not in data["meta"], "passes missing from before the latest view do not matter to it")
        cloudy = lambda *_: ("cloud_or_shadow", {"pixels": 21, "nz_date": "2026-12-19", "acquired_at": "2026-12-18T22:13:58Z", "image": "x"})
        data, text, _ = ask(*season, *only, listing=lost, judge=cloudy)
        check(data["meta"]["status"] == "partial" and "No clear image among those checked; 2 Landsat pass(es)" in text, "cloud on every image that could be read is not cloud on every pass")
        data, text, _ = ask("compare-years", *until, "--days", "40", "--years", "1", *both, listing=[*lost, entry("2025-12-01T22:14:00Z")])
        rows = {(r["source"], r["year"]): r for r in data["results"]}
        check(data["meta"]["partial"] and [rows["landsat", y]["status"] for y in (2026, 2025)] == ["partial"] * 2 and rows["landsat", 2025]["passes_not_held"][0]["nz_date"] == "2025-12-02"
              and "pass_index" not in rows["sentinel-2", 2025] and "not checked: 2025-12-02  landsat-8" in text and "INCOMPLETE" in text, "compare-years names a missing pass in its own year")

        def lacking(refused, *entries):
            with patch.object(landsat.nzfetch, "fetch_json", return_value=listed(*entries)):
                return [m["reason"] for m in landsat.not_held(landsat.listed(171, -43, "a", "b"), landsat.passes(scenes), refused)]
        scenes = [CLEAR_L30["item"]]
        taken = CLEAR_L30["item"]["properties"]["datetime"]
        other_tile = entry(taken[:17] + "20Z", "landsat-9", "HLS.L30.T59GMM.2026344T221420.v2.0")
        check(lacking([], entry(taken, name=CLEAR_L30["item"]["id"].removesuffix(".v2.0"))) == lacking([], other_tile) == lacking([], entry(taken, "landsat-8")) == [],
              "a pass held under another name, tile or satellite label is not missing")
        cut = [{"acquired_at": taken, "pixels_outside_image": 9}]
        check(lacking(cut, other_tile) == ["map_tile_not_in_microsoft_copy"] and lacking(cut, entry(taken, name=CLEAR_L30["item"]["id"])) == [], "a further tile of a pass whose image was cut off is named")
        check(lacking([], *[entry(f"2026-12-14T22:01:{s}Z", name=f"HLS.L30.{t}.x.v2.0") for s, t in ((10, "T59GNM"), (34, "T59GMM"))]) == ["not_in_microsoft_copy"], "two tiles of one missing pass are one pass")
    ago = lambda days: entry((datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    with patch.object(landsat.nzfetch, "fetch_json", return_value=listed(ago(20), ago(3))):
        fresh = landsat.not_held(landsat.listed(171, -43, "a", "b"), [], [])
    check([m["reason"] for m in fresh] == ["not_available_yet", "not_in_microsoft_copy"], "a recent pass is not available yet, an older one is missing")
    check("not available from Microsoft yet" in cli.missing_lines({"passes_not_held": fresh[:1]})[0], "normal delivery time is not worded as a hole")
    index_calls.clear()
    asked = Mock(return_value=listed())
    with patch.object(landsat, "search", return_value=[]), patch.object(sentinel, "search", return_value=[]), patch.object(landsat.nzfetch, "fetch_json", asked), contextlib.redirect_stdout(io.StringIO()):
        cli.main(["history", "--lon", "171.75", "--lat", "-43.9", "--from", "2019-12-01", "--to", "2020-02-01", *both])
    check("temporal=2019-12-31T11" in asked.call_args.kwargs["data"].decode(), "passes from before the Landsat catalogue are not listed as missing")

    # The index cannot be read: the readings stay, but nothing claims to be complete.
    landsat.nzfetch.forget_wait()  # left by the made-up replies above
    for refusal, wait in ((landsat.nzfetch.FetchError("HTTP 503 from cmr"), "417"), (landsat.nzfetch.RateLimited("HTTP 429"), "417"), (landsat.nzfetch.FetchError("invalid JSON from cmr"), None)):
        refusal.retry_after = wait
        for argv in (season, ("latest", *until), ("compare-years", *until, "--days", "40", "--years", "1")):
            index_calls.clear()
            data, text, _ = ask(*argv, *only, listing=refusal)
            state = data["results"][0] if argv[0] == "compare-years" else data["meta"]
            check(data["results"] and data["meta"]["partial"] and state["status"] == "partial" and state["pass_index"]["status"] == "could_not_check" and "passes_not_held" not in state
                  and "completeness could not be confirmed" in text and "pass exists" not in state.get("warning", ""), f"{argv[0]} still answers when the index cannot be read, and does not claim to be complete")
            check(state["pass_index"].get("retry_after") == wait and (not wait or f"retry after: {wait}" in text), "the wait the index asks for is passed on")
            if argv[0] == "compare-years":  # asked twice: for the JSON and the text answer
                check(len(index_calls) == (2 if wait else 4), "after a request to wait the index is not asked again")
    unknown, short = entry("2026-12-14T22:01:00Z", "landsat-7"), {**listed(entry("2026-12-14T22:01:00Z")), "hits": 2}
    for reply in ({"errors": ["x"]}, listed({"umm": {}}), listed(unknown), short):
        with patch.object(landsat.nzfetch, "fetch_json", return_value=reply):
            fails(lambda: landsat.listed(171, -43, "a", "b"), 6, "a changed or cut index reply is an error, not a list with nothing missing")


def main():
    try:
        for name in fixture_checks():
            print(f"[PASS] fixture {name}")
    except AssertionError as exc:
        print(f"[FAIL] fixture {exc}")
        return 1
    command = [sys.executable, str(SKILL_DIR / "scripts/cli.py"), "history", "--lon", "171.75", "--lat", "-43.9",
               "--from", "2026-11-18", "--to", "2026-12-14", "--json"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=50, check=False)
    except subprocess.TimeoutExpired:
        print("[SKIP] network error: live reading timed out")
        return 0
    payload = json.loads(done.stdout)
    if done.returncode in (4, 5):
        print(f"[SKIP] {payload['error']['message']}")
        return 0
    try:
        assert done.returncode == 0, payload
        refused = {r["nz_date"]: r["reason"] for r in payload["meta"]["refused"]}
        assert [r["nz_date"] for r in payload["results"]] == ["2026-11-19"] and refused["2026-12-14"] == "clamped_to_zero"
        assert payload["results"][0]["ndvi_median"] == .869
        print("[PASS] live: good scene read at 0.869 and the clamped scene refused")
    except (AssertionError, KeyError) as exc:
        if payload.get("meta", {}).get("passes_unreadable"):
            print("[SKIP] network error: some live image files could not be read")
            return 0
        print(f"[FAIL] live reading: {exc}")
        return 1
    return live_landsat()


def live_landsat():
    command = [sys.executable, str(SKILL_DIR / "scripts/cli.py"), "history", "--lon", "171.75", "--lat", "-43.9",
               "--from", "2026-12-11", "--to", "2026-12-19", "--source", "landsat", "--json"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
    except subprocess.TimeoutExpired:
        print("[SKIP] network error: live Landsat reading timed out")
        return 0
    payload = json.loads(done.stdout)
    if done.returncode in (4, 5):
        print(f"[SKIP] {payload['error']['message']}")
        return 0
    if payload["meta"].get("passes_unreadable"):
        print("[SKIP] network error: some live Landsat files could not be read")
        return 0
    rows = payload["results"]
    # NASA may reprocess an image, so the value may move a little.
    if done.returncode or [r["nz_date"] for r in rows] != ["2026-12-11"] or abs(rows[0]["ndvi_median"] - .816) > .02:
        print(f"[FAIL] live Landsat reading: {payload.get('error') or rows}")
        return 1
    print(f"[PASS] live: Landsat scene read at {rows[0]['ndvi_median']} and the cloudy one refused")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
