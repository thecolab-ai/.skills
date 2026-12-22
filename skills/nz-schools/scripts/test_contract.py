#!/usr/bin/env python3
"""Deterministic repository contract test for nz-schools."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import math
import os
import struct
import sys
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import audit_skill  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location("nz_schools_cli_contract", SKILL_DIR / "scripts" / "cli.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_parser_contracts() -> tuple[int, list[str]]:
    import schools_directory as sd

    cli = _load_cli()
    assertions = 0
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        nonlocal assertions
        assertions += 1
        if not cond:
            errors.append(msg)

    raw_rows = json.loads((SKILL_DIR / "tests" / "fixtures" / "schools.json").read_text(encoding="utf-8"))
    rows = [
        sd.normalize(r, source_url="https://catalogue.data.govt.nz/test.csv", retrieved_at="2026-07-19T00:00:00Z", last_modified="2026-07-18")
        for r in raw_rows
    ]
    check(len(rows) >= 3 and rows[0]["school_id"] == "7", "fixture schools normalisation failed")

    # 1. NaN / Inf / bool coordinates fail closed in _number (never produce NaN in output)
    bad_coord = dict(raw_rows[0], Latitude="NaN", Longitude="inf")
    norm_bad = sd.normalize(bad_coord, source_url="https://catalogue.data.govt.nz/test.csv", retrieved_at="2026-07-19T00:00:00Z", last_modified=None)
    check(norm_bad["latitude"] is None and norm_bad["longitude"] is None,
          f"_number accepted NaN/inf: lat={norm_bad['latitude']!r}, lon={norm_bad['longitude']!r}")
    bool_coord = dict(raw_rows[0], Latitude=True, Longitude=False)
    norm_bool = sd.normalize(bool_coord, source_url="https://catalogue.data.govt.nz/test.csv", retrieved_at="2026-07-19T00:00:00Z", last_modified=None)
    check(norm_bool["latitude"] is None and norm_bool["longitude"] is None,
          f"_number accepted bool coordinates: {norm_bool['latitude']!r}, {norm_bool['longitude']!r}")

    # 2. Antipodal haversine_km must clamp to [0, 1] and never raise ValueError
    try:
        dist = sd.haversine_km(0.0, 0.0, 0.0, 180.0)
        dist2 = sd.haversine_km(-36.8485, 174.7633, 36.8485, -5.2367)
        check(math.isfinite(dist) and math.isfinite(dist2) and dist > 20000, f"unexpected antipodal haversine: {dist}, {dist2}")
    except ValueError as exc:
        check(False, f"haversine_km raised ValueError on antipodal coords: {exc}")

    # 3. Non-dict CKAN result must fail closed with exit 6 (never uncaught AttributeError)
    def run_cli_with_mock(argv: list[str], responses: list[object]) -> tuple[int, str, str]:
        it = iter(responses)
        orig_fetch = cli.nzfetch.fetch_json
        cli.nzfetch.fetch_json = lambda *a, **kw: next(it)
        old_argv = sys.argv
        out, err = io.StringIO(), io.StringIO()
        try:
            sys.argv = [str(SKILL_DIR / "scripts" / "cli.py"), *argv]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main()
            return code, out.getvalue(), err.getvalue()
        finally:
            cli.nzfetch.fetch_json = orig_fetch
            sys.argv = old_argv

    for bad_meta in ({"result": None}, {"result": ["not-a-dict"]}, "not-a-dict"):
        try:
            code, _, err = run_cli_with_mock(["search", "okaihau", "--json"], [bad_meta, {"result": {"records": []}}])
            check(code == 6 and "source_schema_failure" in err, f"non-dict metadata did not fail closed with exit 6: code={code} err={err!r}")
        except Exception as exc:
            check(False, f"non-dict metadata raised uncaught {type(exc).__name__}: {exc}")

    for bad_payload in ({"result": None}, {"result": {"records": None}}, {"result": {"records": "oops"}}):
        try:
            code, _, err = run_cli_with_mock(
                ["search", "okaihau", "--json"],
                [{"result": {"url": "https://catalogue.data.govt.nz/test.csv", "last_modified": "2026-07-18"}}, bad_payload],
            )
            check(code == 6 and "source_schema_failure" in err, f"malformed payload did not fail closed with exit 6: code={code} err={err!r}")
        except Exception as exc:
            check(False, f"malformed payload raised uncaught {type(exc).__name__}: {exc}")

    # 4. Human default output (without --json) must be human-readable text, NOT raw JSON
    code, out, err = run_cli_with_mock(
        ["search", "okaihau"],
        [
            {"result": {"url": "https://catalogue.data.govt.nz/test.csv", "last_modified": "2026-07-18"}},
            {"result": {"records": raw_rows, "total": len(raw_rows)}},
        ],
    )
    check(code == 0, f"default human search failed with exit {code}: {err}")
    is_json = False
    try:
        json.loads(out)
        is_json = True
    except json.JSONDecodeError:
        is_json = False
    check(not is_json and "Okaihau" in out, f"default output without --json should be human text, not raw JSON: {out[:120]!r}")

    # 5. Pagination: when total > len(records), must fetch subsequent pages rather than silently truncating
    code, out, err = run_cli_with_mock(
        ["school", str(raw_rows[2]["School_Id"]), "--json"],
        [
            {"result": {"url": "https://catalogue.data.govt.nz/test.csv", "last_modified": "2026-07-18"}},
            {"result": {"records": raw_rows[:2], "total": len(raw_rows)}},
            {"result": {"records": raw_rows[2:], "total": len(raw_rows)}},
        ],
    )
    try:
        parsed = json.loads(out) if code == 0 else {}
    except json.JSONDecodeError:
        parsed = {}
    check(code == 0 and len(parsed.get("data") or []) == 1 and parsed["data"][0]["school_id"] == str(raw_rows[2]["School_Id"]),
          f"paginated fetch did not retrieve page 2 record: code={code} data={parsed.get('data')!r} err={err!r}")

    # 6. Neighbouring valid inputs: nearest + opened_since still work
    check(sd.nearest(rows, -35.32, 173.76, 1)[0]["school_id"] == "7", "nearest valid lookup failed")
    check(len(sd.opened_since(rows, date(2026, 1, 1), 10)) >= 1, "opened_since valid lookup failed")

    return assertions, errors


# Eight real regions from the Ministry's file dated 26 November 2026. Avondale
# College is re-written in the large-shape form the full file uses for big zones.
ZONE_ZIP = (SKILL_DIR / "tests" / "fixtures" / "enrolment-zones-november-2026-excerpt.zip").read_bytes()
ZONE_PAGE = '<a href="https://www.educationcounts.govt.nz/__data/assets/file/0003/108606/Enrolmentschememaster.zip">master</a>'
DIRECTORY = [
    {"School_Id": 78, "Org_Name": "Avondale College", "Enrolment_Scheme": "Yes"},
    {"School_Id": 3765, "Org_Name": "Maheno School", "Enrolment_Scheme": "Yes"},
    {"School_Id": 7, "Org_Name": "Okaihau College", "Enrolment_Scheme": "No"},
]


def _edited_zip(kind: str, change) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(ZONE_ZIP)) as source, zipfile.ZipFile(out, "w") as target:
        for name in source.namelist():
            body = source.read(name)
            target.writestr(name, change(body) if name.endswith(kind) else body)
    return out.getvalue()


def _damaged_zip(body: bytes, member: str) -> bytes:
    """The same ZIP with an intact directory but one member's compressed data damaged, which raises zlib.error."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(body)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        offset = target.getinfo(member).header_offset + 30 + len(member)
    broken = bytearray(out.getvalue())
    broken[offset] = 0xFF
    return bytes(broken)


def _run_zone_contracts() -> tuple[int, list[str]]:
    cli = _load_cli()
    errors: list[str] = []
    assertions = 0

    def check(cond: bool, msg: str) -> None:
        nonlocal assertions
        assertions += 1
        if not cond:
            errors.append(msg)

    def zone(*argv: str, body: bytes = ZONE_ZIP, page: str = ZONE_PAGE, error=None, directory=DIRECTORY, today=date(2026, 12, 22)):
        def fetch_text(url, **_kw):
            if error:
                raise error
            return page

        def fetch_json(url, **_kw):
            if directory is None:
                raise cli.nzfetch.Blocked("bot challenge")
            return {"success": True, "result": {"records": directory, "total": len(directory)}}

        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"XDG_CACHE_HOME": folder}), patch.multiple(
            cli.nzfetch, fetch_text=fetch_text, fetch_json=fetch_json, fetch_bytes=lambda url, **_kw: (body, "application/zip", url)
        ), patch.object(sys, "argv", ["cli.py", "zone", *argv, "--json"]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with patch("enrolment_zones.nz_today", lambda: today):
                try:
                    code = cli.main()
                except SystemExit as exc:
                    code = int(exc.code or 0)
        return code, json.loads(out.getvalue()) if out.getvalue() else {}, err.getvalue()

    # "In effect" turns over at New Zealand midnight, in daylight time and in standard time.
    import enrolment_zones as ez

    def nz_today_at(instant: str) -> date:
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromisoformat(instant).astimezone(tz)

        with patch.object(ez, "datetime", Clock):
            return ez.nz_today()

    for instant, expected in (
        ("2026-12-22T10:59:59+00:00", date(2026, 12, 22)), ("2026-12-22T11:00:00+00:00", date(2026, 12, 23)),
        ("2026-12-22T11:30:00+00:00", date(2026, 12, 23)), ("2026-12-22T12:30:00+00:00", date(2026, 12, 23)),
        ("2027-06-30T11:30:00+00:00", date(2027, 6, 30)), ("2027-06-30T12:00:00+00:00", date(2027, 7, 1)),
        ("2026-09-26T11:30:00+00:00", date(2026, 9, 26)), ("2026-09-27T11:30:00+00:00", date(2026, 9, 28)),
        ("2027-04-03T11:30:00+00:00", date(2027, 4, 4)), ("2027-04-04T11:30:00+00:00", date(2027, 4, 4)),
    ):
        today = nz_today_at(instant)
        check(today == expected, f"NZ date at {instant}: {today}")
    code, data, _ = zone("--lat", "-38.140129", "--lon", "176.225567", today=nz_today_at("2026-12-31T11:30:00+00:00"))
    check(data["data"][0]["effective_date"] == "2027-01-01" and data["data"][0]["in_effect"] is True, "a zone was late to start in daylight time")

    # The cache reuses and replaces its own file, and never replaces one it can't prove it wrote.
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"XDG_CACHE_HOME": folder}):
        calls: list[str] = []
        fetch = lambda url, **_kw: (calls.append(url), (ZONE_ZIP, "application/zip", url))[1]  # noqa: E731
        path = Path(folder) / "nz-schools" / "enrolment-zones.cache"
        with patch.multiple(cli.nzfetch, fetch_text=lambda url, **_kw: ZONE_PAGE, fetch_bytes=fetch):
            first, again = ez.fetch_zip(), ez.fetch_zip()
            check(first == again and len(calls) == 1, "a fresh download was not reused")
            with patch.object(ez, "CACHE_SECONDS", 0):
                before = path.stat().st_ino
                ez.fetch_zip()
            check(len(calls) == 2 and path.stat().st_ino != before, "the skill's own old cache was not replaced")
            written = path.read_bytes()
            for mine in (b"my file", b"", written + b"x", written[:-1], b"\n[]\n" + ZONE_ZIP):
                path.write_bytes(mine)
                body = ez.fetch_zip()[0]
                check(body == ZONE_ZIP and path.read_bytes() == mine, "a file the skill didn't write was replaced")
            # The same if a file arrives at the cache's path during the download.
            path.write_bytes(written)
            arrive = lambda url, **_kw: (path.write_bytes(b"my file"), (ZONE_ZIP, "application/zip", url))[1]  # noqa: E731
            with patch.object(ez, "CACHE_SECONDS", 0), patch.object(cli.nzfetch, "fetch_bytes", arrive):
                check(ez.fetch_zip()[0] == ZONE_ZIP and path.read_bytes() == b"my file", "a file that arrived mid-download was replaced")
            # The same if it arrives while the old cache is hashed after the download, however it is written.
            def put(body: bytes) -> None:
                arriving = path.with_name("arriving")
                arriving.write_bytes(body)
                os.replace(arriving, path)

            for replace in (put, path.write_bytes):
                path.write_bytes(written)
                hashes: list[int] = []

                def sha256(body: bytes) -> object:
                    hashes.append(1)
                    if len(hashes) == 3:  # 1: cache before the download, 2: the download, 3: cache after it
                        replace(b"my file")
                    return hashlib.sha256(body)

                with patch.object(ez, "CACHE_SECONDS", 0), patch.object(ez, "hashlib", SimpleNamespace(sha256=sha256)):
                    check(ez.fetch_zip()[0] == ZONE_ZIP and len(hashes) == 3, "the swap was not made during the last check")
                check(path.read_bytes() == b"my file", "a file that arrived during the last check was replaced")
            # A zone file some lookup couldn't read is not kept, and the old one stays.
            path.write_bytes(written)
            for label, body in (
                ("renamed column", _edited_zip("TAB", lambda b: b.replace(b"EffectiveDate", b"StartDate"))),
                ("lost rows", _edited_zip("ID", lambda b: b[:-4])),
                ("cut geometry", _edited_zip("MAP", lambda b: b[:40000])),
            ):
                with patch.object(ez, "CACHE_SECONDS", 0), patch.object(cli.nzfetch, "fetch_bytes", lambda url, **_kw: (body, "application/zip", url)):
                    try:
                        ez.fetch_zip()
                        check(False, f"{label}: an unreadable zone file was accepted")
                    except ValueError:
                        pass
                check(path.read_bytes() == written, f"{label}: an unreadable zone file replaced a good one")
        check([p.name for p in path.parent.iterdir()] == [path.name], "temporary cache files were left behind")

    # Overlapping zones, checked against the same point in a published GIS copy.
    code, data, err = zone("--lat", "-36.895", "--lon", "174.7")
    names = [row["zone_name"] for row in data.get("data", [])]
    check(code == 0 and names == ["Avondale College", "Avondale Intermediate", "Avondale Primary School (Auckland)"], f"zones at point: {code} {names} {err}")
    notes = " ".join(data.get("warnings", []))
    check("3 mapped zones cover this point" in notes and "Confirm with the school" in notes, f"overlap or confirmation missing: {notes}")
    check(data.get("source", {}).get("latest_data") == "2026-11-26", "zone file version missing")

    # 20 m either side of a real Avondale Primary boundary.
    code, data, _ = zone("--lat", "-36.886346", "--lon", "174.700857")
    row = [r for r in data.get("data", []) if r["school_id"] == "1213"]
    check(bool(row) and row[0]["metres_to_boundary"] == 20 and "20 m inside" in " ".join(data["warnings"]), f"near-inside: {row}")
    code, data, _ = zone("--lat", "-36.885986", "--lon", "174.700833")
    check([r["school_id"] for r in data.get("data", [])] == ["78", "1212"] and "20 m outside" in " ".join(data["warnings"]), f"near-outside: {data.get('data')}")

    # A point in a hole is outside the zone.
    code, data, _ = zone("--lat", "-43.662277", "--lon", "172.495111")
    check(code == 0 and data.get("data") == [] and "No mapped zone covers this point" in " ".join(data["warnings"]), f"hole: {data}")

    # A zone that starts later is flagged, and stops being flagged once it applies.
    code, data, _ = zone("--lat", "-38.140129", "--lon", "176.225567")
    check(data["data"][0]["in_effect"] is False and "starts on 2027-01-01" in " ".join(data["warnings"]), f"future zone: {data}")
    code, data, _ = zone("--lat", "-38.140129", "--lon", "176.225567", today=date(2027, 1, 1))
    check(data["data"][0]["in_effect"] is True, "zone not in effect on its start date")
    code, data, _ = zone("--school", "3045", today=date(2028, 1, 1))
    check(data["data"][0]["zones"][0]["in_effect"] is None and "gives no start date" in " ".join(data["warnings"]), f"undated zone: {data}")
    check(any(w.startswith("Stale") for w in data["warnings"]), "old zone file not flagged")

    # Schools with several zones, a scheme but no map, no scheme, and unknown.
    for school, directory, status, count in (
        ("452", DIRECTORY, "mapped_zone", 2),
        ("3765", DIRECTORY, "scheme_without_mapped_zone", 0),
        ("7", DIRECTORY, "no_enrolment_scheme", 0),
        ("3765", None, "unknown", 0),
    ):
        code, data, err = zone("--school", school, directory=directory)
        row = data.get("data", [{}])[0]
        check(code == 0 and row.get("zone_status") == status and len(row.get("zones", [])) == count, f"school {school}: {code} {row} {err}")
    code, data, _ = zone("--school", "78", "--lat", "-36.895", "--lon", "174.7")
    check(data["data"][0]["point_in_mapped_zone"] is True, "school and point not combined")
    code, data, _ = zone("--school", "7", "--lat", "-36.895", "--lon", "174.7")
    check(data["data"][0]["point_in_mapped_zone"] is None, "a school with no zone must not read as out of zone")

    for label, code_wanted, argv, kwargs in (
        ("unknown school", 2, ("--school", "99999"), {}),
        ("no arguments", 2, (), {}),
        ("half a point", 2, ("--lat", "-36.9"), {}),
        ("swapped point", 2, ("--lat", "174.7", "--lon", "-36.895"), {}),
        ("NaN point", 2, ("--lat", "nan", "--lon", "174"), {}),
        ("address", 7, ("--address", "1 Example Street"), {}),
        ("moved file", 6, ("--school", "78"), {"page": "<html></html>"}),
        ("not a ZIP", 6, ("--school", "78"), {"body": b"<html></html>"}),
        ("renamed column", 6, ("--school", "78"), {"body": _edited_zip("TAB", lambda b: b.replace(b"EffectiveDate", b"StartDate"))}),
        ("new column type", 6, ("--school", "78"), {"body": _edited_zip("TAB", lambda b: b.replace(b"SchoolID Integer", b"SchoolID Decimal (9,3)"))}),
        ("other map grid", 6, ("--school", "78"), {"body": _edited_zip("MAP", lambda b: b[:0x190] + struct.pack("<d", 171.0) + b[0x198:])}),
        ("cut geometry", 6, ("--lat", "-36.895", "--lon", "174.7"), {"body": _edited_zip("MAP", lambda b: b[:40000])}),
        *((f"damaged {name}", 6, ("--school", "78"), {"body": _damaged_zip(ZONE_ZIP, name)}) for name in zipfile.ZipFile(io.BytesIO(ZONE_ZIP)).namelist()
          if name.rsplit(".", 1)[-1].lower() in ("tab", "dat", "id", "map")),
        ("lost rows", 6, ("--school", "78"), {"body": _edited_zip("ID", lambda b: b[:-4])}),
        ("blocked", 4, ("--school", "78"), {"error": cli.nzfetch.Blocked("HTTP 403")}),
        ("outage", 5, ("--school", "78"), {"error": cli.nzfetch.FetchError("timed out")}),
    ):
        code, data, err = zone(*argv, **kwargs)
        check(code == code_wanted and not data and "Traceback" not in err, f"{label}: exit {code}, wanted {code_wanted}: {err or data}")
    return assertions, errors


def main() -> int:
    result = audit_skill(SKILL_DIR)
    extra_assertions, extra_errors = _run_parser_contracts()
    zone_assertions, zone_errors = _run_zone_contracts()
    extra_assertions += zone_assertions
    extra_errors += zone_errors
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + extra_assertions
    result["checks"].extend(("parser_contract", "zone_contract"))
    result["errors"].extend(extra_errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
