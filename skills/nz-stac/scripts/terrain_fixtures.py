"""Offline checks of LERC decoding, boundary selection, slope and point elevation."""
from __future__ import annotations

import base64
import contextlib
import copy
import io
import json
import math
import struct
import tempfile
import tracemalloc
import zlib
from pathlib import Path
from unittest.mock import Mock, patch

import boundary
import cli
import dem

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


class Sheet:
    """A stand-in 1 m sheet whose heights come from a function of whole-metre east, north."""
    pixel = 1

    def __init__(self, west, north, width, height, value):
        self.west, self.north, self.width, self.height, self.value_at = west, north, width, height, value

    def rows(self, row0, row1, col0, col1):
        for row in range(max(row0, 0), min(row1, self.height)):
            cols = range(max(col0, 0), min(col1, self.width))
            if cols:
                yield row, cols[0], [self.value_at(self.west + c, self.north - 1 - row) for c in cols]


def lerc(side, valid, low, high, mask=b"", tail=b"", micro=8):
    """A synthetic single-band float32 LERC2 version 3 blob."""
    blob = (b"Lerc2 " + struct.pack("<iI", 3, 0) + struct.pack("<6i", side, side, valid, micro, 0, 6)
            + struct.pack("<3di", 0.5, low, high, len(mask)) + mask + tail)
    return blob[:30] + struct.pack("<i", len(blob)) + blob[34:]


def checks(auckland_dem, offline):
    passed = []

    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        passed.append(name)

    def fails(action, code, name):
        try:
            action()
        except (dem.RasterError, cli.SourceError) as exc:
            check(exc.code == code, name)
        except boundary.BoundaryError:
            check(code == 2, name)
        else:
            raise AssertionError(name)

    # A real LINZ LERC tile, against values from a separate decoder.
    sample = json.loads((FIXTURES / "lerc-tile.json").read_text())
    blob, size = base64.b64decode(sample["blob"]), sample["size"]
    full = dem.decode_lerc2(blob, size)
    land = [v for v in full if v > -1000]
    check(len(land) == sample["land_cells"] and abs(sum(land) - sample["sum_m"]) < .01
          and all(abs(full[i] - v) < 1e-3 for i, v in sample["samples"]), "real LERC2 elevation tile decodes to reference values")
    part = dem.decode_lerc2(blob, size, (100, 140, 200, 260))
    check(all(part[r * size + c] == full[r * size + c] for r in range(100, 140) for c in range(200, 260))
          and None in part, "windowed LERC decode equals the full decode inside the window")
    fails(lambda: dem.decode_lerc2(blob[:-5], size), 6, "truncated LERC tile is an error")
    broken = bytearray(blob)
    broken[len(blob) // 2] ^= 255
    broken[len(blob) // 2 + 40] ^= 255
    try:
        changed = dem.decode_lerc2(bytes(broken), size) != full
    except dem.RasterError as exc:
        changed = exc.code == 6
    check(changed, "corrupt LERC bytes never raise an untyped failure")
    fails(lambda: dem.decode_lerc2(b"\x89PNG" + blob, size), 7, "other compression is unsupported, not guessed")
    # Regression: sizes read from a corrupt file were allocated before anything checked them.
    fails(lambda: dem.decode_lerc2(lerc(2048, 0, 0, 0), 2048), 7, "a tile larger than LINZ uses is refused")
    check(dem.decode_lerc2(lerc(16, 0, 0, 0), 16) == [None] * 256, "an empty small tile still decodes")
    long_mask = struct.pack("<hB", -32767, 255) * 200 + struct.pack("<h", -32768)
    fails(lambda: dem.decode_lerc2(lerc(16, 256, 1.0, 1.0, mask=long_mask), 16), 6, "a mask longer than its tile is refused")
    check(dem.decode_lerc2(lerc(16, 256, 1.0, 1.0, mask=struct.pack("<hBh", -32, 255, -32768)), 16) == [1.0] * 256,
          "a mask of the tile's length still decodes")
    def cog_header(tile):
        entries = [(256, "I", [24000]), (257, "I", [36000]), (258, "H", [32]), (259, "H", [34887]), (277, "H", [1]),
                   (322, "I", [tile]), (323, "I", [tile]), (324, "I", [0]), (325, "I", [0]), (339, "H", [3]),
                   (33550, "d", [1.0, 1.0, 0.0]), (33922, "d", [0, 0, 0, 1000000.0, 5000000.0, 0]), (50674, "I", [4, 0])]
        head, extra = struct.pack("<2sHIH", b"II", 42, 8, len(entries)), b""
        data_at = 8 + 2 + 12 * len(entries) + 4
        for tag, code, values in entries:
            packed = struct.pack(f"<{len(values)}{code}", *values)
            slot = packed.ljust(4, b"\0") if len(packed) <= 4 else struct.pack("<I", data_at + len(extra))
            extra += packed if len(packed) > 4 else b""
            head += struct.pack("<HHI", tag, {"H": 3, "I": 4, "d": 12}[code], len(values)) + slot
        return (head + b"\0" * 4 + extra).ljust(dem.HEADER_BYTES, b"\0")

    for tile, ok in ((512, True), (4096, False)):
        with patch.object(dem, "fetch_range", return_value=cog_header(tile)):
            if ok:
                check(dem.Cog("https://nz-elevation.s3.ap-southeast-2.amazonaws.com/x.tiff").size == 512, "a 512-pixel tile header reads")
            else:
                fails(lambda: dem.Cog("https://nz-elevation.s3.ap-southeast-2.amazonaws.com/x.tiff"), 7,
                      "a header declaring tiles larger than LINZ uses is refused")
    huge_block = lerc(16, 256, 0.0, 10.0, tail=b"\x00\x81\x00\x00" + struct.pack("<I", 5_000_000))
    tracemalloc.start()
    try:
        fails(lambda: dem.decode_lerc2(huge_block, 16), 6, "a block claiming millions of cells is refused")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    check(peak < 8 << 20, f"a block claiming millions of cells is refused before allocating them (peak {peak} bytes)")

    # The research cross-check: 4 ha Southland block, against Environment Southland's own slope service.
    block = json.loads((FIXTURES / "southland-slope.json").read_text())
    window = tuple(block["window"])
    width = window[2] - window[0]
    raw = zlib.decompress(base64.b64decode(block["zlib_int16"]))
    values = []
    for i, step in enumerate(struct.unpack(f"<{len(raw) // 2}h", raw)):
        values.append(step + (values[i - 1] if i % width else values[i - width] if i else block["base_mm"]))
    heights = {(window[0] + i % width, window[1] + i // width): v / 1000 for i, v in enumerate(values)}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "block.geojson"
        path.write_text(json.dumps(block["boundary"]))
        polygons = [[[cli.nztm(*p) for p in ring] for ring in rings] for rings in boundary.load(path)]
        for name, doc in (("open ring", {"type": "Polygon", "coordinates": [[[170, -45], [170.1, -45], [170.1, -45.1], [170, -45.1]]]}),
                          ("two paddocks", {"type": "FeatureCollection", "features": [{}, {}]}),
                          ("projected metres", {"type": "Polygon", "coordinates": [[[1247842, 4877959], [1248042, 4877959], [1248042, 4878159], [1247842, 4877959]]]}),
                          ("line", {"type": "LineString", "coordinates": []}), ("empty", {"type": "MultiPolygon", "coordinates": []}),
                          ("not an object", [1])):
            path.write_text(json.dumps(doc))
            fails(lambda: boundary.load(path), 2, f"boundary file rejected: {name}")
    grid = dem.empty_grid(window)
    south = Sheet(window[0], window[3], width, window[3] - window[1], lambda e, n: heights[e, n])
    dem.add_sheet(grid, window, south)
    found = dem.terrain(grid, window, polygons, 10)
    fine, council = found["slope_deg"]["1m"], block["council_check"]
    check((fine["mean"], fine["median"], fine["max"]) == (6.64, 6.26, 49.99) and fine["cells"] == council["cells"] == 40000
          and round(100 * fine["share_over_threshold"], 1) == 11.2, "Southland block repeats the research slope figures")
    check(abs(fine["mean"] - council["mean"]) < .01 and abs(fine["median"] - council["median"]) < .15
          and abs(fine["max"] - council["max"]) < .3, "Southland block matches the council slope service")
    check(found["slope_deg"]["10m"]["share_over_threshold"] < .05 and found["downslope_aspect"]["overall_direction"] == "NE",
          "smoothing changes the steep share, and aspect is north-east")

    # A plane falling to the south-west, split between two sheets, then with one sheet missing.
    drop = math.tan(math.radians(12)) / math.sqrt(2)
    plane = lambda e, n: 500 + drop * (e - 1000) + drop * (n - 1000)
    ring = [(1010, 1010), (1090, 1010), (1090, 1090), (1010, 1090), (1010, 1010)]
    window = (980, 980, 1120, 1120)
    west, east = Sheet(900, 1200, 150, 300, plane), Sheet(1050, 1200, 150, 300, plane)
    grid = dem.empty_grid(window)
    dem.add_sheet(grid, window, west)
    half = dem.terrain(copy.deepcopy(grid), window, [[ring]], 10)
    check(half["coverage"]["1m"] == {"cells": 80 * 39, "cells_in_area": 6400}, "a missing sheet lowers the valid cell count")
    dem.add_sheet(grid, window, east)
    joined = dem.terrain(grid, window, [[ring]], 10)
    check(joined["coverage"]["1m"]["cells"] == 6400 and all(abs(joined["slope_deg"][k][m] - 12) < .01 for k in ("1m", "5m", "10m") for m in ("mean", "max")),
          "a block across two sheets has no seam")
    check(joined["downslope_aspect"]["overall_bearing_deg"] == 225 and joined["downslope_aspect"]["share_by_direction"]["SW"] == 1,
          "aspect is the downhill compass direction")
    hole = [(1030, 1030), (1050, 1030), (1050, 1050), (1030, 1050), (1030, 1030)]
    check(dem.terrain(grid, window, [[ring, hole]], 10)["coverage"]["1m"]["cells_in_area"] == 6000, "holes in a boundary are left out")
    level = dem.empty_grid(window)
    dem.add_sheet(level, window, Sheet(900, 1200, 300, 300, lambda e, n: 5.0))
    flat = dem.terrain(level, window, [[ring]], 10)["downslope_aspect"]
    check(flat["overall_bearing_deg"] is None and flat["share_flat_under_2deg"] == 1, "flat ground gets no invented direction")

    # Area rules and the no-fallback rule, with only the national 1 m catalogue available.
    national = cli.collection_url(cli.NATIONAL_DEM)
    catalogue = {"type": "Collection", "id": "x", "title": "New Zealand LiDAR 1m DEM", "license": "CC-BY-4.0", "gsd": 1,
                 "links": [{"rel": "item", "href": "./AS21.json"}]}
    asked = []

    def only_national(url):
        asked.append(url)
        return copy.deepcopy(catalogue)

    square = lambda side, tall=None: [[[(1500000, 5200000), (1500000 + side, 5200000), (1500000 + side, 5200000 + (tall or side)),
                                       (1500000, 5200000 + (tall or side)), (1500000, 5200000)]]]
    # Regression: 2 m inside the edge of the LiDAR every 1 m cell has a slope but a third of the 10 m cells do not,
    # and the answer was still called complete.
    sheet = Sheet(1499998, 5201000, 4000, 4000, lambda e, n: (e - 1499998) * .2)
    tile = {"id": "AS21", "cog_assets": [{"url": "https://example.test/AS21.tiff"}]}
    for box, status, cells in ((square(30), "partial", ((900, 900), (30, 36), (6, 9))), (square(3), "complete", ((9, 9), (1, 1), (0, 0)))):
        if status == "complete":
            box = [[[(x + 502, y) for x, y in r] for r in rings] for rings in box]
        with patch.object(cli, "fetch_json", side_effect=only_national), patch.object(cli, "grid_bounds", return_value=(1499000, 5199000, 1504000, 5202000)), \
                patch.object(cli, "tile_record", return_value=tile), patch.object(cli, "survey_dates", return_value=({}, False)), patch.object(dem, "Cog", return_value=sheet):
            result = cli.slope_result(box, 5, {})
        record = result["results"][0]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.print_slope(result)
        text = out.getvalue()
        check(record["status"] == status and tuple(tuple(row.values()) for row in record["coverage"].values()) == cells, f"slope near the LiDAR edge is {status}: {record['coverage']}")
        if status == "partial":
            check(record["valid_share"] == 1 and "30 of 36 at 5m, 6 of 9 at 10m" in record["warning"] and "10m cells (only 6 of 9 cells)" in text
                  and "In the 6 of 9 10 m cells with data: Overall" in text and record["downslope_aspect"]["cells_in_area"] == 9, "the text says which cell sizes fall short")
        else:
            check("warning" not in record and "10m cells: no cell of this size is centred" in text, "an area smaller than a 10 m cell is not called incomplete")
    asked.clear()
    with patch.object(cli, "fetch_json", side_effect=only_national):
        record = cli.slope_result(square(100), 10, {})["results"][0]
        check(record["status"] == "no_data" and record["valid_share"] == 0 and record["slope_deg"]["1m"] is None and record["warning"]
              and asked == [national], "no LiDAR gives no_data and never reads the 8 m map")
        asked.clear()
        fails(lambda: cli.slope_result(square(1100), 10, {}), 7, "area limit")
        sliver = [[[(1500000, 5200000), (1503000, 5203000), (1503020, 5203000), (1500000, 5200000)]]]
        fails(lambda: cli.slope_result(sliver, 10, {}), 7, "long thin boundary limited by its box")
        bow = [[[(0, 0), (100, 100), (100, 0), (0, 90), (0, 0)]]]
        fails(lambda: cli.slope_result(bow, 10, {}), 2, "crossing boundary edges")
        check(not asked, "area limits apply before any request")
        catalogue["gsd"] = 8
        fails(lambda: cli.slope_result(square(100), 10, {}), 6, "a changed national resolution is an error")

    derived = {"links": [{"rel": "derived_from", "href": "s3://nz-elevation/a/old_2010/dem_1m/2193/BA31_10000_0505.json"},
                         {"rel": "derived_from", "href": "s3://nz-elevation/a/new_2024/dem_1m/2193/BA31_10000_0505.json"},
                         {"rel": "derived_from", "href": "s3://nz-elevation/a/new_2024/dem_1m/2193/BA31_10000_0101.json"}]}
    dates = lambda url: {"properties": {"start_datetime": "2024-01-01T00:00:00Z", "end_datetime": "2024-02-01T00:00:00Z"} if "new" in url else {}}
    with patch.object(cli, "fetch_json", side_effect=dates) as fetched:
        surveys, complete = cli.merge_surveys([cli.survey_dates(derived, (1752000, 5911000, 1752100, 5911100))])
    check(fetched.call_count == 2 and len(surveys) == 2 and not complete and surveys[0]["capture_end"] == "2024-02-01T00:00:00Z"
          and surveys[1]["capture_end"] is None, "every overlapping survey is listed and unknown dates stay unknown")

    # Regression: point gave the national collection's newest date, 2026, for a cell surveyed up to January 2024.
    base = cli.ROOTS["elevation"].removesuffix("catalog.json")
    sheet_dates = {"start_datetime": "2005-01-01T00:00:00Z", "end_datetime": "2025-05-05T00:00:00Z"}
    summary = {"kind": "elevation", "product": "DEM", "resolution_m": 1}
    old, new, undated = ({"start_datetime": "2010-01-01T00:00:00Z", "end_datetime": "2010-02-01T00:00:00Z"},
                         {"start_datetime": "2020-12-14T11:00:00Z", "end_datetime": "2024-01-29T11:00:00Z"}, {})

    def national_point(selector, local, height, own=sheet_dates, neighbour=None):
        surveys = {f"{base}a/s{i}/dem_1m/2193/BA31_10000_0505.json": {"properties": props} for i, props in enumerate(local)}
        item = {"properties": own, "links": [{"rel": "derived_from", "href": u.replace(base, "s3://nz-elevation/")} for u in surveys]}
        dated = lambda: {"latest_data": "2025-05-05T00:00:00Z"}
        found = {"command": "tiles", "collection": selector, "bbox": [174.72, -36.9] * 2, "count": 1, "truncated": False,
                 "latest_data": "2026-05-02T12:00:00Z", "source_url": base,
                 "tiles": [{"id": "BA31", "collection": selector, "source_url": base + "a/own/BA31.json", **dated(), "cog_assets": [{"url": base + "BA31.tiff", **dated()}]}]}
        if neighbour is not None:
            neighbour_url = base + "a/own/BA32.json"
            surveys[neighbour_url] = {"properties": neighbour, "links": []}
            found["tiles"].append({"id": "BA32", "collection": selector, "source_url": neighbour_url,
                                   **dated(), "cog_assets": [{"url": base + "BA32.tiff", **dated()}]})
            found["count"] = 2
        run = lambda *extra: ["cli.py", "point", "--lon", "174.72", "--lat", "-36.9", "--collection", selector, *extra]
        texts = []
        for argv in (run("--json"), run("--format", "geojson"), run()):
            out = io.StringIO()
            with patch.object(cli, "fetch_json", side_effect=lambda url: surveys.get(url, item)), patch.object(cli, "collection_summary", return_value={**summary, "collection": selector}), \
                    patch.object(cli, "find_tiles", return_value=copy.deepcopy(found)), patch.object(cli, "grid_bounds", return_value=(0, 0, 9e6, 9e6)), \
                    patch.object(dem, "Cog") as cog, patch("sys.argv", argv), contextlib.redirect_stdout(out):
                cog.return_value.value.return_value = height
                check(cli.main() == 0, "point runs")
                if neighbour is not None:
                    cog.assert_called_once_with(base + "BA31.tiff")
            texts.append(out.getvalue())
        record, shape = json.loads(texts[0]), json.loads(texts[1])
        check(shape["latest_data"] == shape["features"][0]["properties"]["latest_data"] == record["latest_data"], "GeoJSON gives the same date as JSON")
        return record, texts[2]

    national_dsm, region = cli.NATIONAL_DEM.replace("dem_1m", "dsm_1m"), "elevation:a/own/dem_1m/2193"
    newest = new["end_datetime"]
    for selector, local, height, latest, local_latest, words in (
            (cli.NATIONAL_DEM, [new], 5.374, newest, newest, "The one survey here was captured 2020-12-14T11:00:00Z to 2024-01-29T11:00:00Z"),
            (national_dsm, [new], 5.374, newest, newest, "The one survey here"),
            (cli.NATIONAL_DEM, [old, new], 5.374, None, newest, "uncertain: 2 surveys cover this point"),
            (cli.NATIONAL_DEM, [old, undated], 5.374, None, old["end_datetime"], "dates are incomplete"),
            (cli.NATIONAL_DEM, [undated], 5.374, None, None, "No survey date is known here"),
            (cli.NATIONAL_DEM, [], 5.374, None, None, "No survey date is known here"),
            (cli.NATIONAL_DEM, [new], None, None, None, "This collection has no height at this point")):
        record, text = national_point(selector, local, height)
        case = f"{len(local)} surveys, {words}"
        check((record["latest_data"], record["local_latest_survey"], record["local_capture_certain"]) == (latest, local_latest, latest is not None), f"point dates the cell, not the country: {case}")
        check(record["collection_latest_data"] == "2026-05-02T12:00:00Z" and len(record["surveys"]) == len(local), f"the collection date is labelled: {case}")
        check(all("latest_data" not in r and r["sheet_latest_data"] == "2025-05-05T00:00:00Z" for r in (record["tiles"][0], record["tiles"][0]["cog_assets"][0])), "a sheet's date is labelled as the sheet's")
        check(words in record["local_capture_note"] and record["local_capture_note"] in text and text.count("\nSurvey elevation:") == len(local)
              and "not a date for this point: 2026-05-02" in text, f"the text says the same: {case}")
    for own, latest in ((new, newest), ({"datetime": newest}, newest), (undated, None)):
        record, _ = national_point(region, [], 5.374, own)
        check(record["latest_data"] == record["local_latest_survey"] == record["tiles"][0]["latest_data"] == latest and record["local_capture_certain"] == bool(latest)
              and record["collection_latest_data"] == "2026-05-02T12:00:00Z", "a regional tile is dated by itself, never by its collection")

    earlier = {"datetime": "2021-01-01T00:00:00Z"}
    for own, latest in ((earlier, earlier["datetime"]), (undated, None)):
        record, text = national_point(region, [], 5.374, own, neighbour=new)
        check(record["sampling_status"] == "sampled" and record["elevation"] == 5.374
              and record["tiles"][1]["latest_data"] == newest, "the newer touching tile remains visible")
        check(record["latest_data"] == record["local_latest_survey"] == latest
              and record["local_capture_certain"] == (latest is not None),
              "only the tile that supplied the height can date the cell")
        if latest is None:
            check("dates are incomplete" in record["local_capture_note"] and record["local_capture_note"] in text,
                  "an undated sampled tile has an uncertainty reason")

    # Regression: a neighbour tile whose dates could not be read stopped the answer, though another tile held the cell.
    tiles = [{"id": name, "collection": region, "source_url": f"{base}a/own/{name}.json", "latest_data": newest,
              "cog_assets": [{"url": f"{base}{name}.tiff", "latest_data": newest}]} for name in ("BA31", "BA32")]

    def beside(down, heights):
        def item(url):
            if any(name in url for name in down):
                raise cli.SourceError("network error: down", 5)
            return {"properties": new, "links": []}
        with patch.object(cli, "fetch_json", side_effect=item), patch.object(cli, "collection_url", return_value=base), \
                patch.object(cli, "collection_summary", return_value={**summary, "collection": region}), \
                patch.object(cli, "find_tiles", return_value={"tiles": copy.deepcopy(tiles), "latest_data": newest}), patch.object(dem, "Cog") as cog:
            cog.side_effect = lambda url: Mock(value=lambda east, north: heights[url[-9:-5]])
            return cli.point_result(region, 174.72, -36.9)

    # The collection itself is read first, so only the tiles' own files are down here.
    for down, heights, at in ((["BA32"], {"BA31": 5.0, "BA32": None}, 1), (["BA31"], {"BA31": None, "BA32": 6.0}, 0)):
        record = beside(down, heights)
        check(record["elevation"] in (5.0, 6.0) and record["latest_data"] == newest and record["local_capture_certain"], "a neighbour's unread dates do not stop the answer")
        check("latest_data" not in record["tiles"][at] and record["tiles"][at]["sheet_latest_data"] is None, "the unread tile gives no date")
    fails(lambda: beside(["BA31"], {"BA31": 5.0, "BA32": None}), 5, "the tile that holds the cell must be dated")
    fails(lambda: beside(["BA32"], {"BA31": None, "BA32": None}), 5, "with no height anywhere every tile must be dated")

    # Regression: 1.5 m inside BA31 is outside its longitude and latitude outline, so only BB31 was asked and the point had no height.
    outlines = {"BA31": [[174.4762296, -36.6224014], [174.4824669, -36.9468242], [174.7519006, -36.9431544], [174.744531, -36.6187744], [174.4762296, -36.6224014]],
                "BB31": [[174.4824669, -36.9468242], [174.4888049, -37.2712283], [174.7593892, -37.2675153], [174.7519006, -36.9431544], [174.4824669, -36.9468242]]}
    seam = {"links": [{"rel": "item", "href": f"./{name}.json"} for name in outlines]}

    def seam_item(url):
        name = url.rsplit("/", 1)[-1][:4]
        ring = outlines.get(name)
        return seam if ring is None else {
            "type": "Feature", "id": name, "properties": new, "links": [], "geometry": {"type": "Polygon", "coordinates": [ring]},
            "bbox": [min(p[0] for p in ring), min(p[1] for p in ring), max(p[0] for p in ring), max(p[1] for p in ring)],
            "assets": {"visual": {"href": f"./{name}.tiff", "type": "image/tiff; application=geotiff; profile=cloud-optimized"}}}

    lon, lat = 174.549829586, -36.945950466
    with patch.object(cli, "fetch_json", side_effect=seam_item), patch.object(cli, "collection_url", return_value=base + "a/own/dem_1m/2193/collection.json"), \
            patch.object(cli, "collection_summary", return_value={**summary, "collection": region, "licence": "CC-BY-4.0", "latest_data": newest}):
        check(not cli.geometry_hits_bbox(seam_item("BA31")["geometry"], [lon, lat, lon, lat]), "the outline misses the point")
        names = lambda bbox: [tile["id"] for tile in cli.find_tiles(region, bbox)["tiles"]]
        check(names([lon, lat, lon, lat]) == ["BA31"], "a point beside a seam gets the sheet that holds it")
        check(names([lon, lat - .0001, lon, lat - .0001]) == ["BB31"], "a point past the seam gets the next sheet")
        check(names([lon, lat - .001, lon + .001, lat + .001]) == ["BA31", "BB31"], "a box across the seam gets both")

    # Point elevation: read, missing, unsupported and unreachable are four different answers.
    class Fake:
        answer = 47.287

        def __init__(self, url):
            if isinstance(self.answer, Exception):
                raise self.answer

        def value(self, east, north):
            return self.answer

    with patch.object(cli, "fetch_json", side_effect=offline), patch.object(dem, "Cog", Fake):
        point = cli.point_result(auckland_dem, 174.72, -36.9)
        check(point["sampling_status"] == "sampled" and point["elevation"] == 47.287 and point["value_units"] == "metres", "point returns a real elevation")
        Fake.answer = None
        point = cli.point_result(auckland_dem, 174.72, -36.9)
        check(point["sampling_status"] == "nodata" and point["elevation"] is None, "point nodata is not a height")
        Fake.answer = dem.RasterError("Elevation file does not use LERC compression", 7)
        point = cli.point_result(auckland_dem, 174.72, -36.9)
        check(point["sampling_status"] == "sampling_required" and point["elevation"] is None
              and "gdallocationinfo" in point["tiles"][0]["gdal_command"], "unsupported compression offers GDAL sampling")
        check(point["latest_data"] is None and point["local_capture_certain"] is False
              and "still needs sampling" in point["local_capture_note"], "an unsampled cell has no confirmed capture date")
        check(point["survey_dates_complete"] and point["local_latest_survey"] == point["surveys"][0]["capture_end"]
              == "2024-06-26T12:00:00Z", "capture evidence is available before sampling")
        Fake.answer = dem.RasterError("network error: down", 5)
        fails(lambda: cli.point_result(auckland_dem, 174.72, -36.9), 5, "unreachable elevation file is an error")
        out = io.StringIO()
        with patch("sys.argv", ["cli.py", "point", "--lon", "174.72", "--lat", "-36.9", "--collection", auckland_dem, "--json"]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main()
        check(code == 5 and json.loads(out.getvalue())["ok"] is False, "CLI reports an unreachable file with exit 5")
    # Regression: a refused elevation file was blamed on the catalogue, and its retry time was lost.
    busy = dem.nzfetch.FetchError("HTTP 503")
    busy.retry_after = "45"
    for failure, code, wait in ((dem.nzfetch.Blocked("403"), 4, None), (busy, 5, "45")):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(cli, "fetch_json", side_effect=offline), patch.object(dem.nzfetch, "fetch_bytes", side_effect=failure), \
                patch("sys.argv", ["cli.py", "point", "--lon", "174.72", "--lat", "-36.9", "--collection", auckland_dem, "--json"]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = cli.main()
        payload = json.loads(out.getvalue())
        check(got == code and payload["source_url"].endswith(".tiff") and payload["retry_after"] == wait
              and ("retry after: 45" in err.getvalue()) == bool(wait), f"a file refused with {failure} is named, with its wait")
    with patch.object(dem.nzfetch, "fetch_bytes", return_value=(b"short", "", "")):
        fails(lambda: dem.exact_range("https://nz-elevation.s3.ap-southeast-2.amazonaws.com/x.tiff", 0, 10), 5, "short range is an error")
        fails(lambda: dem.Cog("https://nz-elevation.s3.ap-southeast-2.amazonaws.com/x.tiff"), 7, "a non-TIFF body is an error")
    return passed
