#!/usr/bin/env python3
"""Offline layer checks, then one bounded live point."""
from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import tracemalloc
import zlib
from pathlib import Path
from unittest.mock import patch

import cli

SKILL_DIR = Path(__file__).resolve().parents[1]


def grid(rows, width, west, north):
    """Wrap LZW rows in the same TIFF layout as the source layer."""
    n = len(rows)
    entries = [(256, "H", [width]), (257, "H", [n]), (258, "H", [32]), (259, "H", [5]), (273, "I", [0] * n), (277, "H", [1]),
               (278, "H", [1]), (279, "I", [len(r) for r in rows]), (317, "H", [1]), (339, "H", [3]),
               (33550, "d", [100, 100, 0]), (33922, "d", [0, 0, 0, west, north, 0])]
    extra_at = 8 + 2 + 12 * len(entries) + 4
    at = extra_at + sum(struct.calcsize(c) * len(v) for _, c, v in entries)
    starts = []
    for row in rows:
        starts.append(at)
        at += len(row)
    head, extra = struct.pack("<2sHIH", b"II", 42, 8, len(entries)), b""
    for tag, code, values in entries:
        packed = struct.pack(f"<{len(values)}{code}", *(starts if tag == 273 else values))
        slot = packed.ljust(4, b"\0") if len(packed) <= 4 else struct.pack("<I", extra_at + len(extra))
        extra += packed if len(packed) > 4 else b""
        head += struct.pack("<HHI", tag, {"H": 3, "I": 4, "d": 12}[code], len(values)) + slot
    return (head + b"\0" * 4 + extra).ljust(starts[0], b"\0") + b"".join(rows)


def fixture_checks():
    passed = []

    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        passed.append(name)

    def fails(action, code, name):
        try:
            action()
        except cli.SourceError as exc:
            check(exc.code == code, name)
        else:
            raise AssertionError(name)

    sample = json.loads((SKILL_DIR / "tests/fixtures/drainage-rows.json").read_text())
    width, (west, north) = sample["width"], sample["origin"]
    for row in sample["rows"]:
        packed = base64.b64decode(row["lzw"])
        values = struct.unpack(f"<{width}f", cli.unlzw(packed, width * 4))
        real = [v for v in values if v == v]
        check({str(k): real.count(k) for k in sorted(set(real))} == row["class_counts"], f"drainage row {row['row']} decodes like the reference reader")
        tiff = grid([packed], width, west, north - 100 * row["row"])
        east_north = cli.nztm(row["lon"], row["lat"])
        check(cli.drainage_value(tiff, *east_north) == row["class_at_point"], f"drainage class at {row['lon']}, {row['lat']}")
        check(cli.drainage_value(tiff, 0, 0) is None, "a point off the grid has no value")
        with patch.object(cli, "drainage_tiff", return_value=(tiff, "2026-12-22T00:00:00Z", True)):
            answer = cli.drainage(row["lon"], row["lat"], 0)
        if row["class_at_point"] == 0:
            check(answer["status"] == "unknown" and answer["drainage_class"] is None, "drainage 0 is unknown, never a class")
        else:
            check(answer["status"] == "ok" and answer["drainage_class"] == 5 and "good" in answer["meaning"], "drainage 5 is good")
        fails(lambda: cli.unlzw(packed[:-40], width * 4), 6, "a short drainage row is an error")
    for value, expected in ((float("nan"), None), (7.0, 6), (2.5, 6)):
        with patch.object(cli, "drainage_tiff", return_value=(b"", "2026-12-22T00:00:00Z", True)), \
                patch.object(cli, "drainage_value", return_value=None if value != value else value):
            if expected:
                fails(lambda: cli.drainage(170, -45, 0), 6, f"drainage {value} is a changed format")
            else:
                check(cli.drainage(170, -45, 0)["status"] == "no_data", "no drainage value is no_data")

    # The pinned archive member, its checksum and the local copy.
    body = b"layer" * 50
    squeezed = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = squeezed.compress(body) + squeezed.flush()
    name = cli.MEMBER["name"]
    member = struct.pack("<IHHHHHIIIHH", 0x04034B50, 20, 0, 8, 0, 0, zlib.crc32(body), len(packed), len(body), len(name), 0) + name + packed
    pinned = {**cli.MEMBER, "packed": len(packed), "size": len(body), "crc": zlib.crc32(body), "length": len(member)}
    with patch.object(cli, "MEMBER", pinned), tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"XDG_CACHE_HOME": folder}):
        check(cli.unpack_member(member) == body, "archive member unpacks")
        fails(lambda: cli.unpack_member(b"PK" + member), 6, "a moved archive member is an error")
        with patch.object(cli, "MEMBER", {**pinned, "crc": 1}):
            fails(lambda: cli.unpack_member(member), 6, "a changed layer fails its checksum")
        fails(lambda: cli.unpack_member(member[:-4]), 6, "a cut-off layer is an error")
        # Regression: a corrupt member was inflated in full before its size was checked.
        squeezed = zlib.compressobj(9, zlib.DEFLATED, -15)
        bomb = squeezed.compress(b"\0" * (48 << 20)) + squeezed.flush()
        swollen = member[:30 + len(name)] + bomb
        tracemalloc.start()
        try:
            with patch.object(cli, "MEMBER", {**pinned, "packed": len(bomb)}):
                fails(lambda: cli.unpack_member(swollen), 6, "an oversized layer is refused")
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        check(peak < 8 << 20, f"an oversized layer is refused without inflating it all (peak {peak} bytes)")
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(member, "", "")) as fetched:
            first, second = cli.drainage_tiff(), cli.drainage_tiff()
            check(fetched.call_count == 1 and first[0] == second[0] == body and second[2] and not first[2], "the layer is downloaded once")
            cli.cache_path().write_bytes(b"damaged")
            check(cli.drainage_tiff()[0] == body and fetched.call_count == 2, "a damaged local copy is replaced")
        cli.cache_path().unlink()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.ResponseTooLarge("whole archive")):
            fails(cli.drainage_tiff, 6, "an ignored byte range does not download the archive")

    def service(features, **extra):
        return patch.object(cli.nzfetch, "fetch_json", return_value={"features": features, **extra})
    use = {"LUCID_2020": "75 - Grassland - High producing", "SUBID_2020": "503 - Grazed - non-dairy",
           "LUCID_1989": "76 - Grassland - Low producing", "SUBID_1989": "0 - Unknown"}
    with service([{"attributes": {**use, "OWNER": "someone"}}]) as asked:
        answer = cli.land_use(170, -45, 0)
        check(answer["land_use_2020"] == {"class": {"code": 75, "name": "Grassland - High producing"}, "subclass": {"code": 503, "name": "Grazed - non-dairy"}}
              and answer["land_use_1989"]["class"]["code"] == 76 and "someone" not in json.dumps(answer), "both years are read, and only the chosen fields")
        check("OWNER" not in asked.call_args.args[0] and "outFields=LUCID_2020" in asked.call_args.args[0], "only the chosen fields are requested")
    with service([]):
        check(cli.land_use(170, -45, 0)["status"] == "no_data", "no land use polygon is no_data")
    with service([{"attributes": use}, {"attributes": {**use, "LUCID_2020": "73 - Post 1989 Forest"}}]):
        check(cli.land_use(170, -45, 0)["status"] == "ambiguous", "a point on a boundary keeps both answers")
    with service([{"attributes": {"LUCID_2021": "x"}}]):
        fails(lambda: cli.land_use(170, -45, 0), 6, "a renamed land use field is an error")
    with service([{"attributes": {**use, "LUCID_2020": "Grassland"}}]):
        fails(lambda: cli.land_use(170, -45, 0), 6, "a changed land use code is an error")
    with patch.object(cli.nzfetch, "fetch_json", return_value={"error": {"code": 400, "message": "Invalid query"}}):
        fails(lambda: cli.land_use(170, -45, 0), 6, "a service error is not an empty answer")

    east, north = cli.nztm(170, -45)
    line = lambda offset, name, kind: {"attributes": {"name": name, "feat_type": kind},
                                       "geometry": {"paths": [[[east - 500, north + offset], [east + 500, north + offset]]]}}
    with service([line(900, "Named Creek", "river_cl"), line(400, None, "river_cl"), line(100, "", "drain_cl"),
                  {"attributes": {"name": "Corner Stream", "feat_type": "river_cl"}, "geometry": {"paths": [[[east + 950, north + 950], [east + 960, north + 960]]]}}]):
        answer = cli.river(170, -45, 1000)
        check(answer["nearest_river"] == {"distance_m": 400, "name": None, "type": "river"} and answer["nearest_named"]["name"] == "Named Creek"
              and answer["nearest_canal_or_drain"]["distance_m"] == 100, "rivers are kept apart from drains, and unnamed ones are counted")
    with service([]):
        answer = cli.river(170, -45, 1000)
        check(answer["status"] == "none_mapped_within_radius" and answer["search_radius_m"] == 1000, "none found is tied to the search radius")
    with service([line(1, "x", "river_cl")], exceededTransferLimit=True):
        fails(lambda: cli.river(170, -45, 1000), 7, "a cut-short river answer is an error")
    with service([line(1, "x", "lake")]):
        fails(lambda: cli.river(170, -45, 1000), 6, "an unknown waterway type is an error")

    def run(*arguments):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main([*arguments, "--json"])
        return code, json.loads(out.getvalue())
    down = lambda *_: (_ for _ in ()).throw(cli.SourceError("network error: down", 5))
    fine = lambda *_: {"status": "ok"}
    with patch.dict(cli.READERS, {"drainage": down, "land-use": fine, "river": fine}):
        code, answer = run("point", "--lon", "170", "--lat", "-45")
        check(code == 0 and answer["meta"]["complete"] is False and answer["results"][0]["status"] == "unavailable" and answer["meta"]["warning"],
              "one unreachable layer makes a marked partial answer")
        code, answer = run("point", "--lon", "170", "--lat", "-45", "--layer", "drainage")
        check(code == 5 and answer["results"] == [] and answer["error"]["type"] == "upstream_unavailable", "an unreachable only layer fails")
        check(answer["meta"]["source_url"] == cli.LAYERS["drainage"]["source_url"], "the error cites the layer that was asked for")
    limited = lambda *_: (_ for _ in ()).throw(cli.SourceError("network error: rate limited by the source", 4, "120"))
    for first, second in ((down, limited), (limited, down)):
        with patch.dict(cli.READERS, {"drainage": first, "river": second}):
            code, answer = run("point", "--lon", "170", "--lat", "-45", "--layer", "drainage", "--layer", "river")
            check(code == 4 and answer["error"]["retry_after"] == "120" and "down" in answer["error"]["message"]
                  and {gap["code"] for gap in answer["meta"]["layers_not_read"]} == {4, 5}, "mixed failures keep every cause and the retry time")
    for arguments in (("point", "--lon", "-45", "--lat", "170"), ("point", "--lon", "nan", "--lat", "-45"), ("point", "--lon", "170", "--lat", "-45", "--layer", "soil"),
                      ("point", "--lon", "170", "--lat", "-45", "--river-radius", "50000")):
        check(run(*arguments)[0] == 2, "bad input refused: " + " ".join(arguments))
    code, answer = run("sources")
    needed = {"source_url", "publisher", "licence", "scale", "data_date", "latest_data", "caution", "landing_page"}
    check(code == 0 and len(answer["results"]) == 3 and all(needed <= r.keys() and r["licence"] == "CC BY 4.0" for r in answer["results"]),
          "every layer states its source, scale, date and licence")
    return passed


def main():
    try:
        for name in fixture_checks():
            print(f"[PASS] fixture {name}")
    except AssertionError as exc:
        print(f"[FAIL] fixture {exc}")
        return 1
    try:
        done = subprocess.run([sys.executable, str(SKILL_DIR / "scripts/cli.py"), "point", "--lon", "168.44", "--lat", "-46.16", "--json"],
                              capture_output=True, text=True, timeout=100, check=False)
    except subprocess.TimeoutExpired:
        print("[SKIP] network error: live point timed out")
        return 0
    payload = json.loads(done.stdout)
    if done.returncode in (4, 5):
        print(f"[SKIP] {payload['error']['message']}")
        return 0
    if done.returncode:
        print(f"[FAIL] live point: {payload['error']['message']}")
        return 1
    failures = 0
    expected = {"drainage": lambda r: r["drainage_class"] == 5, "land-use": lambda r: r["land_use_2020"]["class"]["code"] == 75,
                "river": lambda r: r["nearest_river"]["distance_m"] < 2000}
    for record in payload["results"]:
        if record["status"] == "unavailable" and record["error_code"] in (4, 5):
            print(f"[SKIP] {record['layer']}: {record['error']}")
        elif record["status"] == "ok" and expected[record["layer"]](record):
            print(f"[PASS] live {record['layer']} at the Southland point")
        else:
            print(f"[FAIL] live {record['layer']}: {record}")
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
