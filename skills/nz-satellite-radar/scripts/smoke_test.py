#!/usr/bin/env python3
"""Offline image and rule checks, then one bounded live reading."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import math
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
from unittest.mock import patch

import boundary
import cli
import radar

SKILL_DIR = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((SKILL_DIR / "tests/fixtures/sentinel-pass.json").read_text())
PASS = FIXTURE["pass"]
SPOT = (171.75, -43.9)
EMPTY = -32768.0
SIDE = radar.TILE_SIDE


def tiff(value, west, north, *, zone=59, width=600, height=600, predictor=3, packed=None, sparse=()):
    """A one-band float32 deflate COG with floating-point differencing, like the source files.

    packed, when given, replaces every compressed tile. Tiles numbered in sparse are left out."""
    blobs = []
    across, down = math.ceil(width / SIDE), math.ceil(height / SIDE)
    for number in range(across * down):
        raw = bytearray()
        for r in range(SIDE):
            row = [value(number % across * SIDE + c, number // across * SIDE + r) for c in range(SIDE)]
            big = struct.pack(f">{SIDE}f", *row)
            flat = b"".join(big[place::4] for place in range(4))
            raw += bytes(b - a & 255 for a, b in zip(b"\0" + flat, flat))
        blobs.append(b"" if number in sparse else zlib.compress(bytes(raw), 1) if packed is None else packed)
    keys = [1, 1, 0, 2, 1024, 0, 1, 1, 3072, 0, 1, 32700 + zone]
    entries = [(256, "H", [width]), (257, "H", [height]), (258, "H", [32]), (259, "H", [8]), (277, "H", [1]), (317, "H", [predictor]),
               (322, "H", [SIDE]), (323, "H", [SIDE]), (324, "I", [0] * len(blobs)), (325, "I", [len(b) for b in blobs]), (339, "H", [3]),
               (33550, "d", [10, 10, 0]), (33922, "d", [0, 0, 0, west, north, 0]), (34735, "H", keys), (42113, "s", [b"-32768\0"])]
    wrap = lambda c, v: v[0] if c == "s" else struct.pack(f"<{len(v)}{c}", *v)
    data_at = 8 + 2 + 12 * len(entries) + 4
    first_blob = data_at + sum(len(wrap(c, v)) for _, c, v in entries)
    offsets, at = [], first_blob
    for blob in blobs:
        offsets.append(at)
        at += len(blob)
    head, extra = struct.pack("<2sHIH", b"II", 42, 8, len(entries)), b""
    for tag, c, v in entries:
        body = wrap(c, offsets if tag == 324 else v)
        slot = body.ljust(4, b"\0") if len(body) <= 4 else struct.pack("<I", data_at + len(extra))
        extra += body if len(body) > 4 else b""
        head += struct.pack("<HHI", tag, {"s": 2, "H": 3, "I": 4, "d": 12}[c], len(body) if c == "s" else len(v)) + slot
    return (head + b"\0" * 4 + extra).ljust(first_blob, b"\0") + b"".join(blobs)


def item(day="2026-12-13", platform="sentinel-1d", orbit=73, state="descending", absolute=1, name="a", bands=("vv", "vh"), covers=True):
    """A catalogue record in the source's form."""
    west, south = (171, -45) if covers else (171, -47)
    ring = [[west, south], [west + 2, south], [west + 2, south + 2], [west, south + 2], [west, south]]
    return {"id": f"{day}-{orbit}-{name}", "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"datetime": f"{day}T17:31:07.728283Z", "platform": platform, "sat:relative_orbit": orbit,
                           "sat:orbit_state": state, "sat:absolute_orbit": absolute},
            "assets": {b: {"href": f"https://{radar.IMAGE_HOST}/{day}-{orbit}-{name}-{b}.tif"} for b in bands}}


def entry(day="2026-12-13", platform="Sentinel-1D", orbit=73, state="DESCENDING", absolute=1, mode="IW", start="17:30:55", stop="17:31:20", ring=None):
    """A record in the form of ASF's index."""
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring or [[171, -45], [173, -45], [173, -43], [171, -43], [171, -45]]]},
            "properties": {"platform": platform, "pathNumber": orbit, "orbit": absolute, "flightDirection": state, "beamModeType": mode,
                           "sceneName": f"S1{platform[-1]}_{mode}_{day}T{start}", "startTime": f"{day}T{start}Z", "stopTime": f"{day}T{stop}Z"}}


def fixture_checks():
    passed = []

    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        passed.append(name)

    def fails(action, code, name):
        try:
            action()
        except radar.SourceError as exc:
            check(exc.code == code, name)
            return exc
        except (cli.InputError, boundary.BoundaryError):
            check(code == 2, name)
        else:
            raise AssertionError(name)

    circle = lambda zone: boundary.circle(*radar.utm(*SPOT, zone), 100)
    one = lambda *items: radar.passes(items, SPOT)[0]
    down = radar.SourceError("network error: down", 5, url="https://example.test/x.tif")

    @contextlib.contextmanager
    def images(rule):
        """Stand in for the image files. rule(link) gives the pixels: a number for all, a function of the
        cell's position in the list asked for, an exception to raise, or (zone, one of those)."""
        class Fake:
            def __init__(self, url):
                found = rule(url)
                self.zone, self.rule = found if isinstance(found, tuple) else (59, found)
                if isinstance(self.rule, Exception):
                    raise self.rule

            def values(self, cells):
                return [self.rule(i, cell) if callable(self.rule) else self.rule for i, cell in enumerate(cells)]
        with patch.object(radar, "Cog", Fake):
            yield

    def measured(rule, *items, share=.95):
        with images(rule):
            return radar.measure(one(*(items or (item(),))), circle, share)

    # The real pass: a small bright object carries the VH mean, so the median must stand beside it.
    with images(lambda url: lambda i, cell: PASS["vh" if url == PASS["item"]["assets"]["vh"]["href"] else "vv"][i]):
        reason, real = radar.measure(one(PASS["item"]), circle, .95)
    check(reason is None and (real["pixels"], real["pixels_used"], real["vv_gamma0_db"], real["vh_gamma0_db"]) == (315, 315, -7.49, -7.12)
          and (real["nz_date"], real["nz_time"], real["satellite"], real["relative_orbit"], real["orbit_direction"])
          == ("2026-12-14", "06:31", "Sentinel-1D", 73, "descending"), "the captured pass gives the independently checked reading, on its New Zealand date")
    check(real["vh_median_db"] == -14.29 and real["bright_pixels_dominate"], "a mean carried by a few bright pixels is flagged")

    # Averaging: linear power first, then dB.
    half = lambda i, cell: .1 if i % 2 else .3
    reason, record = measured(lambda url: half if "vv" in url else .02)
    mean = (158 * .3 + 157 * .1) / 315
    check(reason is None and record["vv_gamma0_linear"] == round(mean, 6) and record["vv_gamma0_db"] == round(10 * math.log10(mean), 2) == -6.98
          and not record["bright_pixels_dominate"], "pixels are averaged in linear power, not in dB")
    check(record["vh_vv_ratio_db"] == round(10 * math.log10(.02 / mean), 2) and record["vh_gamma0_db"] == -16.99, "the ratio is VH over VV in dB")
    reason, record = measured(lambda url: .2, item(bands=("vv",)))
    check(reason is None and record["vh_gamma0_db"] is None and record["vh_vv_ratio_db"] is None and "VV only" in record["vh_missing"],
          "an image without VH gives VV and says VH was not recorded")
    check(measured(lambda url: .2, item(bands=("vh",)))[0] == "no_vv_band", "an image without VV is refused by name")

    # Missing pixels are counted, never averaged in, and both bands use the same ground.
    holes = lambda many, value: lambda i, cell: None if i < many else value
    reason, record = measured(lambda url: holes(9, .2) if "vv" in url else half)
    check(reason is None and (record["pixels_used"], record["pixels_no_data"], record["vv_gamma0_linear"]) == (306, 9, .2)
          and record["vh_gamma0_linear"] == .2, "pixels without data are left out of both bands and counted")
    reason, record = measured(lambda url: holes(9, .2) if "vh" in url else lambda i, cell: .9 if i < 9 else .2)
    check(reason is None and record["pixels_used"] == 306 and record["vv_gamma0_linear"] == .2 and record["vh_vv_ratio_db"] == 0, "a gap in VH leaves the same pixels out of VV")
    reason, record = measured(lambda url: holes(40, .2))
    check(reason == "no_data_pixels" and "vv_gamma0_db" not in record and record["valid_share"] == round(275 / 315, 4), "a scene edge through the paddock is refused")
    check(measured(lambda url: holes(40, .2), share=.8)[0] is None, "a lower valid share is the caller's explicit choice")
    check(measured(lambda url: None)[0] == "outside_image", "an image that misses the paddock is refused")
    check(measured(lambda url: lambda i, cell: 4.5e-6 if i < 20 else .2)[0] == "unusable_values", "unmarked filler near an image edge is refused")
    check(measured(lambda url: lambda i, cell: 0.0 if i < 1 else .2)[0] == "unusable_values", "a value with no dB equivalent is refused")

    # Slices of one pass are one reading, also when they lie in different map zones.
    x, y = radar.utm(*SPOT, 59)
    split = math.floor(y / 10)
    north = lambda i, cell: .1 if cell[1] >= split else None
    south = lambda i, cell: .3 if cell[1] < split else None
    slices = item(name="a"), item(name="b", covers=False)
    pair = radar.passes([slices[1], slices[0]], SPOT)
    check(len(pair) == 1 and [s["id"][-1] for s in pair[0]] == ["a", "b"], "slices of one pass are grouped, the one over the paddock first")
    reason, record = measured(lambda url: north if "-a-" in url else south, *slices)
    check(reason is None and record["pixels_used"] == 315 and len(record["images"]) == 2 and .1 < record["vv_gamma0_linear"] < .3, "a paddock across a slice join is one full reading")
    split60 = math.floor(radar.utm(*SPOT, 60)[1] / 10)
    reason, record = measured(lambda url: north if "-a-" in url else (60, lambda i, cell: .3 if cell[1] < split60 + 40 else None), *slices)
    check(reason is None and record["pixels_used"] == 315 and len(record["images"]) == 2, "slices in two map zones are joined on the ground")
    near = radar.move((math.floor(x / 10), split), 59, 60)
    x60, y60 = radar.utm(*SPOT, 60)
    check(abs(near[0] - x60 / 10) < 3 and abs(near[1] - y60 / 10) < 3, "a cell keeps its place in the next map zone")
    check(measured(lambda url: .2 if "-a-" in url else down, *slices)[1]["images"] == [slices[0]["id"]], "a slice that is not needed is not opened or listed")
    check(measured(lambda url: down if "-a-" in url else .2, *slices)[0] is None, "an unreadable slice does not matter when another covers the paddock")
    with images(lambda url: north if "-a-" in url else down):
        try:
            radar.measure(one(*slices), circle, .95)
            check(False, "half a pass must not be a reading")
        except radar.Unreadable as exc:
            check(exc.cause is down, "a slice that is needed and cannot be read makes the pass unreadable")

    # Projection, against figures from a separate implementation of a different series.
    for (lon, lat, zone), want in {(171.75, -43.9, 59): (560231.55, 5138960.48), (178.4, -37.75, 60): (623335.46, 5820999.80), (174.9, -37.728, 59): (843737.62, 5817198.35)}.items():
        got = radar.utm(lon, lat, zone)
        check(math.dist(got, want) < .1, f"projection at {lon}, {lat} ({got})")
        check(math.dist(radar.lonlat(*got, zone), (lon, lat)) < 1e-8, "the projection inverts")

    # The image reader, on synthetic files with known pixels.
    def served(body):
        return patch.object(radar, "fetch_range", side_effect=lambda url, start, length: body[start:start + length])
    at = lambda c, r: (50000 + c, 519999 - r)
    pattern = lambda c, r: EMPTY if c == 5 else math.nan if c == 6 else -.25 if c == 7 else (r * 1000 + c) / 7
    fine = tiff(pattern, 500000, 5200000)
    exact = lambda c, r: struct.unpack("<f", struct.pack("<f", pattern(c, r)))[0]
    with served(fine):
        image = radar.Cog("u")
        spots = [(0, 0), (511, 3), (512, 3), (599, 599), (9, 511), (9, 512), (7, 0)]
        check(image.zone == 59 and image.values([at(*s) for s in spots]) == [exact(*s) for s in spots], "float32 tiles with floating-point differencing decode exactly")
        check(image.values([at(5, 1), at(6, 1), at(-1, 0), at(600, 0), at(0, 600)]) == [None] * 5, "no-data, not-a-number and cells off the image are missing, not zero")
    with served(tiff(pattern, 500000, 5200000, sparse=(1,))):
        check(radar.Cog("u").values([at(0, 0), at(520, 0)]) == [0.0, None], "a tile left out of the file is missing data")
    with served(fine[:-3]):
        fails(lambda: radar.Cog("u").values([at(599, 599)]), 5, "a truncated image tile is an error")
    with served(fine[:-20] + b"\0" * 20):
        fails(lambda: radar.Cog("u").values([at(599, 599)]), 6, "a corrupt image tile is an error")
    with served(b"<html>"):
        fails(lambda: radar.Cog("u"), 6, "a web page in place of an image is an error")
    flat = zlib.compress(b"\0" * (SIDE * SIDE * 4))
    for change in ({"predictor": 2}, {"west": 500003}, {"zone": -40}):
        with served(tiff(pattern, change.pop("west", 500000), 5200000, packed=flat, **change)):
            fails(lambda: radar.Cog("u"), 6, "a changed layout, grid or map zone is an error")
    swollen = tiff(pattern, 500000, 5200000, packed=zlib.compress(b"\0" * (48 << 20), 9))
    tracemalloc.start()
    try:
        with served(swollen):
            fails(lambda: radar.Cog("u").values([at(0, 0)]), 6, "an oversized image tile is refused")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    check(peak < 8 << 20, f"an oversized image tile is refused without decoding it all (peak {peak} bytes)")
    # The catalogue's grid for this 2024 image is wrong, so only the file may say where the pixels are.
    west, north_edge = math.floor(x / 1000) * 1000 - 2000, math.floor(y / 1000) * 1000 + 3000
    placed = tiff(lambda c, r: .5 if math.hypot(west + 10 * c + 5 - x, north_edge - 10 * r - 5 - y) < 130 else .001, west, north_edge)
    with served(placed):
        reason, record = radar.measure(one(FIXTURE["wrong_grid"]), circle, .95)
    check(FIXTURE["wrong_grid"]["properties"]["proj:transform"][4] > 0 and reason is None and record["vv_gamma0_linear"] == .5, "position comes from the image file, not the catalogue")

    # Catalogue records and grouping.
    late, early = item("2026-12-13", "SENTINEL-1A", 73, absolute=9), item("2026-12-11", "sentinel-1c", 125, "ascending", 8)
    groups = radar.passes([early, late, item("2026-12-01", "sentinel-1a", 73, absolute=7)], SPOT)
    check([g[0]["satellite"] for g in groups] == ["Sentinel-1A", "Sentinel-1C", "Sentinel-1A"] and list(radar.by_orbit(groups)) == [(73, "descending"), (125, "ascending")],
          "passes run newest first, both spellings of a satellite match, and orbits are kept apart")
    for spoil in (lambda i: i["assets"]["vv"].update(href="https://elsewhere.example/a.tif"), lambda i: i["properties"].pop("sat:relative_orbit"),
                  lambda i: i["properties"].update({"sat:orbit_state": "sideways"}), lambda i: i.pop("geometry")):
        changed = copy.deepcopy(late)
        spoil(changed)
        fails(lambda: radar.passes([changed], SPOT), 6, "a changed image record is an error")

    # The search must return every page.
    def page(ids, more=False, said=None):
        return {"features": [{"id": i} for i in ids], "numberReturned": len(ids) if said is None else said,
                "links": [{"rel": "next", "body": {"token": "next:x"}}] if more else [{"rel": "self"}]}
    replies = lambda *pages: patch.object(radar.nzfetch, "fetch_json", side_effect=list(pages))
    with replies(page([1], True), page([2])) as call:
        check([i["id"] for i in radar.search([1, 2, 3, 4], "a", "b")] == [1, 2] and json.loads(call.call_args.kwargs["data"]) == {"token": "next:x"}, "search follows the next page")
    with replies(*[page([n], True) for n in range(9)]):
        fails(lambda: radar.search([1, 2, 3, 4], "a", "b"), 6, "a search that never ends is an error, not a short answer")
    for bad in (page([1], said=2), page([1, 1]), {"message": "changed"}):
        with replies(bad):
            fails(lambda: radar.search([1, 2, 3, 4], "a", "b"), 6, "a changed or miscounted search response is an error")

    # The read pass: asked for once, renewed when it runs out or is refused, and never shown.
    def host(statuses, minutes=45):
        """Stand in for both hosts: read passes are numbered, and image requests get these replies in turn."""
        log = []

        class Reply(io.BytesIO):
            headers, status = {}, 206

            def geturl(self):
                return log[-1]

        class Opener:
            def open(self, request, timeout=None):
                log.append(request.full_url)
                if request.full_url == radar.SIGN_URL:
                    until = datetime.now(timezone.utc) + timedelta(minutes=minutes)
                    reply = Reply(json.dumps({"token": f"sig=HIDDEN{len(log)}", "msft:expiry": until.isoformat()}).encode())
                    reply.status = 200  # Only the image bytes are requested as a range.
                    return reply
                status = statuses.pop(0)
                if status != 206:
                    raise urllib.error.HTTPError(request.full_url, status, "no", {"Retry-After": "120"} if status == 429 else {}, None)
                return Reply(b"abc")
        return log, patch.multiple(radar.nzfetch, proxy_url=lambda: "", urllib=radar.nzfetch.urllib), patch.object(radar.nzfetch.urllib.request, "build_opener", lambda *_: Opener())
    link = f"https://{radar.IMAGE_HOST}/a.tif"
    for statuses, minutes, asked, code in (([206, 206], 45, 1, None), ([206, 206], 1, 2, None), ([403, 206, 206], 45, 2, None), ([403, 403], 45, 2, 4), ([404], 45, 1, 5), ([429], 45, 1, 4)):
        name = f"image replies {statuses} with a {minutes} minute pass"
        log, no_proxy, opener = host(list(statuses), minutes)
        with patch.dict(radar._held, clear=True), no_proxy, opener:
            if code is None:
                check(radar.fetch_range(link, 0, 3) == radar.fetch_range(link, 0, 3) == b"abc", name)
            else:
                exc = fails(lambda: radar.fetch_range(link, 0, 3), code, name)
                check("HIDDEN" not in str(exc) + json.dumps(exc.meta) and link in str(exc) and exc.__cause__ is None, "the read pass stays out of errors")
                check(exc.limited == (429 in statuses) and exc.retry_after == ("120" if 429 in statuses else None), "a wait the source asks for is passed on")
        check(log.count(radar.SIGN_URL) == asked, f"read passes asked for: {name}")
    for reply in ({"token": "x"}, {"token": "", "msft:expiry": "2026-01-01T00:00:00Z"}, {"token": "x", "msft:expiry": "soon"}, []):
        with patch.dict(radar._held, clear=True), replies(reply):
            fails(radar.read_pass, 6, "a changed read-access reply is an error")

    # Failures part-way.
    three = radar.passes([item("2026-12-13", absolute=3), item("2026-12-01", absolute=2), item("2026-11-19", absolute=1)], SPOT)
    slow = radar.SourceError("network error: rate limited", 4, "417", limited=True)
    with images(lambda url: .2):
        done = radar.scan(three, circle, .95, 2)
        check(len(done["readings"]) == 2 and done["passes_unchecked"] == 1 and not done["partial"], "stopping at the readings asked for is complete")
        with patch.object(radar, "MAX_PASSES", 1):
            check(radar.scan(three, circle, .95, 2)["partial"], "stopping at the most passes read is partial")
        check(radar.scan([], circle, .95, 1)["status"] == "no_images", "an empty catalogue answer has its own status")
    with images(lambda url: down if "12-13" in url else .2):
        done = radar.scan(three, circle, .95, 3)
        check(len(done["readings"]) == 2 and done["partial"] and done["refused"][0]["reason"] == "image_file_unreadable" and done["refused"][0]["failure"]["code"] == 5,
              "a pass that cannot be read is named and makes the answer partial")
    with images(lambda url: down):
        check("could_not_read" in fails(lambda: radar.scan(three, circle, .95, 3), 5, "no readable pass is an outage, not an empty answer").meta, "each unreadable pass is listed")
    with images(lambda url: slow if "12-01" in url else .2):
        done = radar.scan(three, circle, .95, 3)
        check(len(done["readings"]) == 1 and done["passes_unchecked"] == 2 and done["stopped_by"]["retry_after"] == "417", "readings made before a request to slow down are kept")
    with images(lambda url: slow):
        fails(lambda: radar.scan(three, circle, .95, 3), 4, "a request to slow down stops the run")
    with images(lambda url: None):
        check(radar.scan(three, circle, .95, 3)["status"] == "no_usable_image", "images that miss the paddock are not a reading")
        with patch.object(sys.modules["radar"], "MIN_PIXELS", 400):
            fails(lambda: radar.scan(three, circle, .95, 3), 2, "an area with too few pixels is refused")

    # Commands.
    place = ["--lon", "171.75", "--lat", "-43.9"]
    for arguments in (["latest", "--lon", "-43.9", "--lat", "171.75"], ["latest", "--lon", "171"], ["latest", *place, "--boundary", "x"], ["latest", *place, "--orbit", "176"],
                      ["history", *place, "--from", "2026-02-01", "--to", "2026-01-01"], ["history", *place, "--from", "2020-01-01", "--to", "2025-01-01"],
                      ["history", *place, "--from", "2018-03-13", "--to", "2018-04-01"], ["latest", *place, "--to", "2999-01-01"], ["latest", *place, "--orbit="]):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            check(cli.main(arguments) == 2, "bad input refused: " + " ".join(arguments))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "farm.geojson"
        for corners, words in (((171, 171.1), "limit is 1000 ha"), ((-179.99, 179.99), "180 degree line")):
            a, b = corners
            path.write_text(json.dumps({"type": "Polygon", "coordinates": [[[a, -43], [b, -43], [b, -43.1], [a, -43.1], [a, -43]]]}))
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                check(cli.main(["latest", "--boundary", str(path)]) == 2 and words in err.getvalue(), f"boundary refused before any request: {words}")
    box = lambda *words: cli.area_of(cli.parser().parse_args(["latest", *words]))[0]
    check(box(*place)[0] == [171.69, -43.96, 171.81, -43.84], "the search reaches past the area, because catalogue footprints are up to 1.4 km out")
    check(box("--lon", "179.99", "--lat", "-37.7")[0][2] == 180 and box("--lon=-179.99", "--lat=-44")[0][0] == -180, "the search box stops at the 180 degree line")
    check(cli.same_day(date(2024, 2, 29), 2023) == date(2023, 2, 28), "leap day maps to 28 February")

    asked = []

    held = lambda i: entry(i["properties"]["datetime"][:10], "Sentinel-1" + i["properties"]["platform"][-1].upper(), i["properties"]["sat:relative_orbit"],
                           i["properties"]["sat:orbit_state"].upper(), i["properties"]["sat:absolute_orbit"])
    index_calls = []

    def ask(rule, records, *argv, listing=()):
        """Run a command against made-up images. Returns the JSON answer and the text answer.
        ASF's index lists every image held, and listing besides. An exception in its place is what the index request raises."""
        def index(url, *, data, **_):
            index_calls.append(url)
            query = dict(urllib.parse.parse_qsl(data.decode()))
            if url != radar.INDEX_URL or isinstance(listing, Exception):
                raise listing
            known = [] if callable(records) else [held(i) for i in records]
            return {"features": [f for f in [*known, *listing] if query["start"] <= f["properties"]["startTime"] <= query["end"]]}
        def search(box, start, end):
            asked.append((start, end))
            found = records(start) if callable(records) else [i for i in records if start <= i["properties"]["datetime"] <= end]
            if isinstance(found, Exception):
                raise found
            return found
        texts = []
        for extra in (["--json"], []):
            out, err = io.StringIO(), io.StringIO()
            with images(rule), patch.object(radar, "search", side_effect=search), patch.object(radar.nzfetch, "fetch_json", side_effect=index), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main([argv[0], *place, *argv[1:], *extra])
            texts.append(out.getvalue() + err.getvalue())
        return code, json.loads(texts[0]), texts[1]

    season = [item("2026-12-13", absolute=4), item("2026-12-11", "sentinel-1c", 125, "ascending", 3), item("2026-12-01", absolute=2)]
    level = lambda url: (.1 if "12-01" in url else .3) if "-73-" in url else .6
    until, autumn = ("--to", "2026-12-15"), ("history", "--from", "2026-11-20", "--to", "2026-12-15")
    code, data, text = ask(level, season, *autumn)
    check(code == 0 and [(g["relative_orbit"], g["orbit_direction"], len(g["readings"])) for g in data["results"]] == [(73, "descending", 2), (125, "ascending", 1)]
          and "viewing angle" in data["meta"]["grouping"] and "Orbit 125 ascending" in text and "viewing angle" in text, "history is grouped by orbit and says why")
    check(asked[0] == ("2026-11-19T11:00:00Z", "2026-12-15T10:59:59Z"), "New Zealand days are searched")
    keys = {"satellite", "product", "acquired_at", "nz_date", "pixel_size_m", "pixels", "pixels_used", "pixels_no_data", "source_urls"}
    check(keys <= data["results"][0]["readings"][0].keys() and data["meta"]["units"] and "CC-BY-4.0" in data["meta"]["licence"] and "2026" in data["meta"]["attribution"],
          "every reading names its satellite, product, time and pixels, and the answer its units and licence")
    code, data, text = ask(level, season, *autumn, "--orbit", "125")
    check([g["relative_orbit"] for g in data["results"]] == [125] and len(data["meta"]["orbits_in_catalogue"]) == 2, "one orbit can be chosen")
    code, data, text = ask(level, season, *autumn, "--orbit", "99")
    check(data["meta"]["status"] == "no_images" and "Orbits seen here: 73 descending (2)" in text, "an orbit that never passes here is not mistaken for no radar")
    code, data, text = ask(level, season, *autumn, "--limit", "1")
    check(data["meta"]["truncated"] and "Older passes in this period were not checked" in text, "a history cut short says so")
    code, data, text = ask(lambda url: down if "12-13" in url else .2, season, "latest", *until)
    check(data["results"][0]["nz_date"] == "2026-12-12" and data["meta"]["partial"] and "may not be the latest" in text and "image file unreadable" in text, "latest says a newer pass could not be read")
    code, data, text = ask(level, [], "latest", *until)
    check(code == 0 and data["results"] == [] and data["meta"]["status"] == "no_images" and "holds no matching images" in text, "nowhere images is a plain answer")

    before = [item("2025-12-12", "sentinel-1a", 73, absolute=1)]
    years = ("compare-years", *until, "--years", "1")
    code, data, text = ask(lambda url: .05 if "2025" in url else level(url), season + before, *years)
    row73, row125 = data["results"]
    now, then = row73["years"]
    check(now["vv_gamma0_db"] == -6.99 and now["readings_used"] == 2 and then["vv_gamma0_db"] == -13.01 and then["vv_change_db_from_latest_year"] == -6.02
          and then["satellites"] == ["Sentinel-1A"], "readings of a year are averaged in linear power, then compared within the orbit")
    check(row125["years"][1]["status"] == "no_images" and row125["years"][1]["vv_gamma0_db"] is None and not data["meta"]["partial"] and "Never compare across orbits" in data["meta"]["comparison"],
          "an orbit without images in a year stays empty rather than borrowing another orbit")
    code, data, text = ask(level, lambda start: down if start.startswith("2025") else season, *years)
    check(code == 0 and data["meta"]["partial"] and data["results"][0]["years"][1]["status"] == "could_not_check" and "COULD NOT CHECK" in text, "a year that could not be searched is a named gap")
    code, data, text = ask(lambda url: slow if "-125-" in url else level(url), season + before, *years)
    check(code == 0 and data["meta"]["partial"] and all(y["status"] == "could_not_check" for y in data["results"][1]["years"]) and "retry after: 417" in text,
          "after a request to slow down the rest is not asked for, and the wait is shown")
    code, data, text = ask(lambda url: slow if "2026-12-01-73" in url else level(url), season + before, *years)
    now, then = data["results"][0]["years"]
    check(data["meta"]["partial"] and now["readings_used"] == 1 and then["status"] == "could_not_check" and then["error"]["retry_after"] == "417",
          "a year cut short by a request to slow down keeps its reading, and earlier years are not asked for")
    code, data, text = ask(level, lambda start: down, *years)
    check(code == 5 and len(data["meta"]["not_checked"]) == 2 and data["error"]["type"] == "upstream_unavailable", "no year readable is an error, not empty years")
    code, data, text = ask(level, season, "compare-years", "--to", "2019-03-20", "--years", "1")
    check([w["status"] for w in data["meta"]["windows"]] == ["searched", "before_first_date"] and "before first date" in text, "years before the first usable image are named")

    # Microsoft's copy has holes. Regression: a pass it lacks was never mentioned and the answer looked complete.
    complete = lambda meta: (meta["status"], meta["partial"], meta["passes_not_held"], meta["pass_index"]["status"]) == ("ok", False, [], "none_missing")
    code, data, text = ask(level, season, *autumn)
    check(complete(data["meta"]) and data["meta"]["pass_index"]["passes_listed"] == 3 and "warning" not in data["meta"] and "INCOMPLETE" not in text and "not checked" not in text
          and "alaska.edu" in data["meta"]["checked_against"]["source_url"] and "Alaska Satellite Facility" in text, "a period with no pass missing stays complete, and names the index")
    lost = [entry("2026-12-05", "Sentinel-1C", 146, absolute=77), entry("2026-11-27", absolute=78)]
    with patch.object(radar, "DELIVERY", timedelta(days=-9999)):  # as if long ago
        code, data, text = ask(level, season, *autumn, listing=lost)
        check([(m["nz_date"], m["satellite"], m["relative_orbit"], m["orbit_direction"], m["reason"]) for m in data["meta"]["passes_not_held"]]
              == [("2026-12-06", "Sentinel-1C", 146, "descending", "not_in_microsoft_copy"), ("2026-11-28", "Sentinel-1D", 73, "descending", "not_in_microsoft_copy")]
              and (data["meta"]["status"], data["meta"]["partial"], len(data["results"])) == ("partial", True, 2), "history names each pass the copy lacks, and is partial")
        check("not checked: 2026-12-06  Sentinel-1C orbit 146 descending  ASF lists it" in text and "INCOMPLETE" in text and "2 pass(es) that ASF lists are missing" in data["meta"]["warning"],
              "the text names them too")
        code, data, text = ask(level, season, *autumn, "--orbit", "125", listing=lost)
        check(complete(data["meta"]), "a pass on an orbit that was not asked for is not missing")
        code, data, text = ask(level, season[1:], "latest", *until, listing=[*lost, entry(absolute=4)])
        check([m["nz_date"] for m in data["meta"]["passes_not_held"]] == ["2026-12-14"] and data["meta"]["status"] == "partial" and data["results"][0]["nz_date"] == "2026-12-12"
              and "A newer pass exists that could not be read" in data["meta"]["warning"] and data["meta"]["warning"] in text, "latest names only the newer pass it lacks, and says it exists")
        code, data, text = ask(level, season, "latest", *until, listing=lost)
        check(complete(data["meta"]) and "warning" not in data["meta"], "passes missing from before the latest reading do not matter to it")
        code, data, text = ask(level, [], "latest", *until, listing=lost)
        check(data["results"] == [] and data["meta"]["status"] == "partial" and "INCOMPLETE" in text and "holds no matching images" not in text, "a catalogue without images is not called empty when passes are missing")
        code, data, text = ask(level, season + [item("2025-12-12", "sentinel-1a", 73, absolute=1)], "compare-years", *until, "--years", "1",
                               listing=[entry("2025-12-05", "Sentinel-1A", 146, absolute=79), entry("2025-11-30", "Sentinel-1A", 73, absolute=80)])
        rows = {row["relative_orbit"]: row["years"] for row in data["results"]}
        check(data["meta"]["partial"] and [y["status"] for y in rows[73]] == ["ok", "partial"] and rows[73][1]["passes_not_held"][0]["nz_date"] == "2025-12-01"
              and [y["status"] for y in rows[146]] == ["no_images", "partial"] and [y["status"] for y in rows[125]] == ["ok", "no_images"]
              and "INCOMPLETE" in text and "not checked: 2025-12-06  Sentinel-1A orbit 146" in text, "compare-years names a missing pass in its own year and orbit, also when the copy lacks the whole orbit")
        # The copy holds a pass, but only the slice beside the one over the paddock.
        beside = [entry(absolute=4, start="17:31:20", stop="17:31:45")]
        groups = radar.passes(season[:1], SPOT)
        corners = cli.area_of(cli.parser().parse_args(["latest", *place]))[0][2]
        refused = [{"reason": "outside_image", "images": [groups[0][0]["id"]]}]

        def lacking(refused, *features):
            with replies({"features": list(features)}):
                return [m["reason"] for m in radar.not_held(radar.listed([171.69, -43.96, 171.81, -43.84], corners, "a", "b"), groups, refused)]
        check(lacking(refused, *beside) == ["image_over_area_not_in_microsoft_copy"], "a pass held only as a neighbouring image is named")
        check(lacking([], *beside) == lacking(refused, entry(absolute=4)) == lacking([{**refused[0], "reason": "unusable_values"}], *beside) == [], "a pass that was read, or whose image over the area is held, is not")
        far = [[171, -43.85], [173, -43.85], [173, -42], [171, -42], [171, -43.85]]
        check(lacking([], entry(absolute=9, ring=far)) == [] and lacking([], entry(absolute=9, ring=[[a, b - .051] for a, b in far])) == ["not_in_microsoft_copy"],
              "only a footprint that reaches the area counts, although the search goes 5 km wider")
        check(lacking([], entry(absolute=9, mode="S6")) == ["other_radar_mode"], "a pass in another radar mode is named as that")
        across = [[177, -45], [-179, -45], [-179, -43], [177, -43], [177, -45]]
        with replies({"features": [entry(absolute=9, ring=across)]}, {"features": [entry(absolute=9, ring=across)]}):
            check([len(radar.listed([0, 0, 1, 1], [(lon, -44)], "a", "b")) for lon in (179.5, 171.75)] == [1, 0], "a footprint across the 180 degree line is placed rightly")
    day = lambda back: (datetime.now(timezone.utc) - timedelta(days=back)).date().isoformat()
    with replies({"features": [entry(day(3), absolute=91), entry(day(20), absolute=90)]}):
        fresh = radar.not_held(radar.listed([0, 0, 1, 1], [SPOT], "a", "b"), [])
    check([m["reason"] for m in fresh] == ["not_available_yet", "not_in_microsoft_copy"], "a recent pass is not available yet, an older one is missing")
    check("not available from Microsoft yet" in cli.missing(fresh[0]) and "does not hold" not in cli.missing(fresh[0]), "normal delivery time is not worded as a hole")

    # The index cannot be read: the readings stay, but nothing claims to be complete.
    radar.nzfetch.forget_wait()  # left by the made-up replies above
    for refusal, wait in ((radar.nzfetch.FetchError("HTTP 503 from asf"), "417"), (radar.nzfetch.RateLimited("HTTP 429"), "417"), (radar.nzfetch.FetchError("invalid JSON from asf"), None)):
        refusal.retry_after = wait
        for argv in (autumn, ("latest", *until), ("compare-years", *until, "--years", "1")):
            index_calls.clear()
            code, data, text = ask(level, season, *argv, listing=refusal)
            meta = data["meta"]
            state = meta["windows"][0] if argv[0] == "compare-years" else meta
            check(code == 0 and data["results"] and meta["partial"] and state["pass_index"]["status"] == "could_not_check" and "passes_not_held" not in meta
                  and "completeness could not be confirmed" in text and (argv[0] == "compare-years" or meta["status"] == "partial" and "could not be confirmed" in meta["warning"]
                  and "pass exists" not in meta["warning"]), f"{argv[0]} still answers when the index cannot be read, and does not claim to be complete")
            check(state["pass_index"].get("retry_after") == wait and (not wait or f"retry after: {wait}" in text), "the wait the index asks for is passed on")
            if argv[0] == "compare-years":  # asked twice: for the JSON and the text answer
                check(len(index_calls) == (2 if isinstance(refusal, radar.nzfetch.RateLimited) or wait else 4), "after a request to wait the index is not asked again")
    code, data, text = ask(level, [], "compare-years", *until, "--years", "1", listing=refusal)
    check(data["results"] == [] and data["meta"]["partial"] and text.count("completeness could not be confirmed") == 2, "no images and no index is not an empty answer")
    spoilt = entry()
    del spoilt["properties"]["orbit"]
    for reply in ({"error": "x"}, {"features": [spoilt]}, {"features": [entry(platform="Sentinel-1")]}, {"features": [entry()] * radar.INDEX_LIMIT}):
        with replies(reply):
            fails(lambda: radar.listed([0, 0, 1, 1], [SPOT], "a", "b"), 6, "a changed or cut index reply is an error, not a list with nothing missing")
    return passed


def main():
    try:
        for name in fixture_checks():
            print(f"[PASS] fixture {name}")
    except AssertionError as exc:
        print(f"[FAIL] fixture {exc}")
        return 1
    command = [sys.executable, str(SKILL_DIR / "scripts/cli.py"), "history", "--lon", "171.75", "--lat", "-43.9",
               "--from", "2026-12-01", "--to", "2026-12-14", "--orbit", "73", "--json"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        print("[SKIP] network error: live reading timed out")
        return 0
    payload = json.loads(done.stdout)
    if done.returncode in (4, 5):
        print(f"[SKIP] {payload['error']['message']}")
        return 0
    try:
        assert done.returncode == 0, payload
        if payload["meta"]["passes_unreadable"]:
            print(f"[SKIP] {payload['meta']['refused'][0]['failure']['error']}")
            return 0
        got = [(r["nz_date"], r["pixels_used"], r["vv_gamma0_db"], r["vh_gamma0_db"]) for r in payload["results"][0]["readings"]]
        assert got == [("2026-12-14", 315, -7.49, -7.12), ("2026-12-02", 315, -7.45, -7.54)], got
        print("[PASS] live: both passes match the independently decoded readings")
    except (AssertionError, KeyError, IndexError) as exc:
        print(f"[FAIL] live reading: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
