"""Ministry of Education enrolment-zone file: download, cache and point lookup."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import tempfile
import time
import urllib.parse
import zipfile
import zlib
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import mapinfo
import nzfetch

PAGE_URL = "https://www.educationcounts.govt.nz/data-services/school-enrolment-zones"
HOSTS = {"www.educationcounts.govt.nz"}
PUBLISHER = "Ministry of Education (Education Counts), school enrolment scheme master"
LICENCE = "CC BY 3.0 NZ"
CACHE_SECONDS = 24 * 3600
CACHE_MARKER = b"nz-schools enrolment zone cache 1"
MAX_MEMBER_BYTES = 200 * 1024 * 1024
COLUMNS = {"SchoolID", "PolyID", "PolyName", "ApprovalDate", "EffectiveDate", "INSTTYPE"}
NEAR_BOUNDARY_M = 50
STALE_AFTER_DAYS = 365
WARNINGS = [
    "Confirm with the school before relying on this. The school decides enrolment, and the scheme's written description overrides the map.",
    "The Ministry says these map boundaries are approximate and don't line up exactly with property boundaries.",
]


class ZoneFileError(ValueError):
    """The zone file or its page has changed shape."""


def nz_today() -> date:
    return datetime.now(ZoneInfo("Pacific/Auckland")).date()


def find_file_url(page: str) -> str:
    links = {
        urllib.parse.urljoin(PAGE_URL, href.replace("&amp;", "&"))
        for href in re.findall(r'href="([^"]+)"', page)
        if re.search(r"/enrolmentscheme[^/]*\.zip(\?|$)", href, re.I)
    }
    if len(links) != 1:
        raise ZoneFileError(f"expected one enrolment zone file linked from {PAGE_URL}, found {len(links)}")
    return links.pop()


def cache_dir() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nz-schools"


def still_there(path: Path, opened: os.stat_result) -> bool:
    """Whether path is still the file as it was when opened. Hashing takes a while, and it may be replaced or rewritten meanwhile."""
    now = os.lstat(path)
    return all(getattr(now, name) == getattr(opened, name) for name in ("st_dev", "st_ino", "st_size", "st_mtime_ns"))


def read_cache(path: Path) -> tuple[dict[str, Any], bytes] | None:
    """(record, zip bytes) from a cache file this skill wrote, whatever its age, else None.

    One file holds a marker, a JSON record and the ZIP, so it is replaced in one step
    and its own hash shows whether it is whole and unchanged.
    """
    try:
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            marker, record, body = stream.read().split(b"\n", 2)
            saved = json.loads(record)
            if (
                marker == CACHE_MARKER
                and isinstance(saved["time"], (int, float))
                and all(isinstance(saved[name], str) for name in ("url", "retrieved_at"))
                and hashlib.sha256(body).hexdigest() == saved["sha256"]
                and still_there(path, opened)
            ):
                return saved, body
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def write_cache(path: Path, saved: dict[str, Any], body: bytes) -> None:
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=path.parent)
        with os.fdopen(handle, "wb") as out:
            out.write(b"\n".join((CACHE_MARKER, json.dumps(saved).encode(), body)))
        os.replace(temporary, path)
    except OSError:  # the answer doesn't depend on the cache
        if temporary:
            Path(temporary).unlink(missing_ok=True)


def fetch_zip() -> tuple[bytes, str, str]:
    """Return (zip bytes, source URL, retrieval time). A download is reused for 24 hours."""
    path = cache_dir() / "enrolment-zones.cache"
    cached = read_cache(path)
    if cached and 0 <= time.time() - cached[0]["time"] < CACHE_SECONDS:
        return cached[1], cached[0]["url"], cached[0]["retrieved_at"]
    url = find_file_url(nzfetch.fetch_text(PAGE_URL, timeout=30, allowed_hosts=HOSTS))
    body, _content_type, _final = nzfetch.fetch_bytes(url, timeout=120, allowed_hosts=HOSTS)
    if not zipfile.is_zipfile(io.BytesIO(body)):
        raise ZoneFileError(f"{url} did not return a ZIP file")
    ZoneFile(body).check()  # a file the commands can't read is never kept
    now = time.time()
    retrieved_at = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    saved = {"time": now, "url": url, "retrieved_at": retrieved_at, "sha256": hashlib.sha256(body).hexdigest()}
    # Look again after the download: never replace a file this skill can't prove it wrote.
    if read_cache(path) or not os.path.lexists(path):
        write_cache(path, saved, body)
    return body, url, retrieved_at


class ZoneFile:
    def __init__(self, body: bytes):
        try:
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                members = {}
                for info in archive.infolist():
                    kind = info.filename.rsplit(".", 1)[-1].lower()
                    if kind in {"tab", "dat", "id", "map", "txt"}:
                        if kind in members and kind != "txt":
                            raise ZoneFileError(f"the ZIP holds more than one .{kind} file")
                        if info.file_size > MAX_MEMBER_BYTES:
                            raise ZoneFileError(f"{info.filename} is larger than expected")
                        members[kind] = archive.read(info)
        except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
            raise ZoneFileError(f"the zone ZIP is damaged: {exc}") from exc
        missing = {"tab", "dat", "id", "map"} - set(members)
        if missing:
            raise ZoneFileError(f"the zone ZIP has no .{', .'.join(sorted(missing))} file")
        columns = mapinfo.parse_tab(members["tab"].decode("cp1252", "replace"))
        absent = COLUMNS - {name for name, _kind, _width in columns}
        if absent:
            raise ZoneFileError(f"the zone table has no column(s) {', '.join(sorted(absent))}")
        self.records = mapinfo.read_records(columns, members["dat"])
        self.map = mapinfo.RegionMap(members["map"], members["id"])
        if not self.records or len(members["id"]) != 4 * len(self.records):
            raise ZoneFileError("zone geometry and zone records are out of step")
        self.version = self._version(members.get("txt", b"").decode("cp1252", "replace"))

    def check(self) -> None:
        """Read every zone's shape, as a lookup anywhere in the country would."""
        for number, row in enumerate(self.records):
            if row is not None:
                for _outer, _holes in self.map.polygons(number):
                    pass

    @staticmethod
    def _version(readme: str) -> str | None:
        found = re.search(r"Version as at\s+(\d{1,2})/(\d{1,2})/(\d{4})", readme)
        try:
            return date(int(found[3]), int(found[2]), int(found[1])).isoformat() if found else None
        except ValueError:
            return None

    def _describe(self, number: int, today: date) -> dict[str, Any]:
        row = self.records[number]
        assert row is not None
        effective = row["EffectiveDate"]
        return {
            "school_id": str(row["SchoolID"]),
            "zone_name": row["PolyName"],
            "zone_id": str(row["PolyID"]),
            "school_type": row["INSTTYPE"] or None,
            "approval_date": row["ApprovalDate"],
            "effective_date": effective,
            "in_effect": None if effective is None else effective <= today.isoformat(),
        }

    def at(self, lat: float, lon: float, today: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """(zones that contain the point, zones whose edge is close but don't)."""
        x, y = self.map.to_units(*mapinfo.to_nztm(lat, lon if lon > 0 else lon + 360))
        inside, close = [], []
        for number, row in enumerate(self.records):
            if row is None or not self.map.near(number, x, y, NEAR_BOUNDARY_M):
                continue
            contains = self.map.contains(number, x, y)
            distance = round(self.map.edge_distance_m(number, x, y))
            if contains or distance <= NEAR_BOUNDARY_M:
                zone = self._describe(number, today)
                zone.update(contains_point=contains, metres_to_boundary=distance, near_boundary=distance <= NEAR_BOUNDARY_M)
                (inside if contains else close).append(zone)
        order = lambda zone: (zone["zone_name"], zone["zone_id"])  # noqa: E731
        return sorted(inside, key=order), sorted(close, key=order)

    def for_school(self, school_id: str, today: date) -> list[dict[str, Any]]:
        return [
            self._describe(number, today)
            for number, row in enumerate(self.records)
            if row is not None and str(row["SchoolID"]) == school_id and self.map.has_geometry(number)
        ]


def date_warnings(zones: list[dict[str, Any]], version: str | None, today: date) -> list[str]:
    warnings = []
    for zone in zones:
        if zone["in_effect"] is False:
            warnings.append(
                f"{zone['zone_name']}: this boundary starts on {zone['effective_date']}. "
                "The file doesn't show what applies before then."
            )
        elif zone["in_effect"] is None:
            warnings.append(f"{zone['zone_name']}: the file gives no start date for this zone.")
    if version is None:
        warnings.append("The file doesn't state its version date, so its age is unknown.")
    elif (today - date.fromisoformat(version)).days > STALE_AFTER_DAYS:
        warnings.append(f"Stale: the zone file is dated {version}, more than a year ago.")
    return warnings
