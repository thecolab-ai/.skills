#!/usr/bin/env python3
"""NZ cinemas lightweight showtimes CLI.

Self-contained stdlib wrapper around public read-only cinema showtime endpoints.
No login, booking mutation, browser automation, or third-party dependencies.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import pathlib
import re
import sys
import time
import unicodedata
import urllib.parse
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from result_contract import (  # noqa: E402
    EXIT_BLOCKED,
    EXIT_SCHEMA_FAILURE,
    EXIT_UPSTREAM_UNAVAILABLE,
)

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover - old Python fallback
    ZoneInfo = None  # type: ignore


EVENT_BASE = "https://www.eventcinemas.co.nz"
RIALTO_BASE = "https://www.rialto.co.nz"
HOYTS_API = "https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api"
HOYTS_WEB = "https://www.hoyts.co.nz"
READING_API = "https://prod-api.readingcinemas.com.au"
READING_WEB = "https://readingcinemas.co.nz"

ALL_CHAINS = ("event", "hoyts", "reading", "rialto")
CHAIN_CHOICES = ("event", "hoyts", "reading", "rialto", "berkley", "berkeley")
ALLOWED_HOSTS = (
    "apim-aea.hoyts.co.nz",
    "d2apwscfoijj3f.cloudfront.net",
    "imgix.hoyts.com.au",
    "prod-api.readingcinemas.com.au",
    "readingcinemas.co.nz",
    "www.eventcinemas.co.nz",
    "www.hoyts.co.nz",
    "www.rialto.co.nz",
)

_READING_TOKEN_CACHE: str | None = None


class CliError(Exception):
    def __init__(self, message: str, *, code: int = EXIT_UPSTREAM_UNAVAILABLE) -> None:
        super().__init__(message)
        self.code = code


def clear_reading_token_cache() -> None:
    global _READING_TOKEN_CACHE
    _READING_TOKEN_CACHE = None


def die(message: str, code: int = 1) -> None:
    print(f"nz-cinemas: {message}", file=sys.stderr)
    raise SystemExit(code)


def _schema_error(chain: str, detail: str) -> CliError:
    return CliError(f"{chain}: source schema changed: {detail}", code=EXIT_SCHEMA_FAILURE)


def _require_dict(value: Any, chain: str, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _schema_error(chain, f"expected object for {context}, got {type(value).__name__}")
    return value


def _require_list(value: Any, chain: str, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise _schema_error(chain, f"expected array for {context}, got {type(value).__name__}")
    return value


def _optional_dict(value: Any, chain: str, context: str) -> dict[str, Any]:
    if value is None:
        return {}
    return _require_dict(value, chain, context)


def _optional_list(value: Any, chain: str, context: str) -> list[Any]:
    if value is None:
        return []
    return _require_list(value, chain, context)


def _optional_str(value: Any, chain: str, field: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    raise _schema_error(chain, f"expected string for {field}, got {type(value).__name__}")


def _id_str(value: Any, chain: str, field: str) -> str:
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise _schema_error(chain, f"expected string or integer for {field}, got {type(value).__name__}")
    return str(value)


def _optional_float(value: Any, chain: str, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise _schema_error(chain, f"invalid boolean for {field}")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            num = float(text)
        except ValueError as e:
            raise _schema_error(chain, f"non-numeric {field}: {value!r}") from e
    elif isinstance(value, (int, float)):
        num = float(value)
    else:
        raise _schema_error(chain, f"invalid {field} type: {type(value).__name__}")
    if not math.isfinite(num):
        raise _schema_error(chain, f"non-finite {field}: {value!r}")
    return num


def _optional_int(value: Any, chain: str, field: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise _schema_error(chain, f"invalid boolean for {field}")
    if isinstance(value, int):
        num = value
    elif isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise _schema_error(chain, f"invalid numeric {field}: {value!r}")
        num = int(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            num = int(text)
        except ValueError as e:
            raise _schema_error(chain, f"non-numeric {field}: {value!r}") from e
    else:
        raise _schema_error(chain, f"invalid {field} type: {type(value).__name__}")
    if num < 0:
        raise _schema_error(chain, f"negative {field}: {value!r}")
    return num


def _reject_non_finite_json(token: str) -> Any:
    raise CliError(f"source schema changed: non-finite JSON number {token!r}", code=EXIT_SCHEMA_FAILURE)


def nz_today() -> str:
    if ZoneInfo:
        return datetime.now(ZoneInfo("Pacific/Auckland")).date().isoformat()
    return datetime.now(timezone(timedelta(hours=12))).date().isoformat()


def request_text(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 25,
    expect_json: bool = False,
) -> str:
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    req_headers = {
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
    }
    if headers:
        req_headers.update(headers)
    accept = req_headers.pop("Accept")
    try:
        # Lean headers: cinema CDNs answer a bare request directly; the full
        # Client-Hint / Sec-Fetch-* set adds latency here (this skill fans out
        # across many sites), so keep it minimal — still gets the proxy fallback.
        return nzfetch.fetch_text(
            url,
            timeout=timeout,
            accept=accept,
            headers=req_headers,
            browser_headers=False,
            expect_json=expect_json,
            allowed_hosts=ALLOWED_HOSTS,
        )
    except nzfetch.RateLimited as e:
        raise CliError(f"network error calling {url}: rate_limited: {e}", code=EXIT_BLOCKED)
    except nzfetch.Blocked as e:
        raise CliError(f"network error calling {url}: {e}", code=EXIT_BLOCKED)
    except nzfetch.FetchError as e:
        raise CliError(str(e), code=EXIT_UPSTREAM_UNAVAILABLE)


def request_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 25,
) -> Any:
    raw = request_text(
        url,
        params=params,
        headers={"Accept": "application/json, text/plain, */*", **(headers or {})},
        timeout=timeout,
        expect_json=True,
    )
    try:
        return json.loads(raw, parse_constant=_reject_non_finite_json)
    except json.JSONDecodeError as e:
        raise CliError(f"invalid JSON from {url}: {e}", code=EXIT_SCHEMA_FAILURE)


def norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def clean_text(value: Any) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def abs_url(base: str, value: Any) -> str | None:
    if not value:
        return None
    return urllib.parse.urljoin(base, str(value))


def selected_chains(chain: str | None) -> list[str]:
    if not chain:
        return list(ALL_CHAINS)
    if chain == "berkeley":
        return ["berkley"]
    return [chain]


def matches_query(record: dict[str, Any], query: str | None, keys: tuple[str, ...]) -> bool:
    if query is None:
        return True
    qn = norm(query)
    if not qn:
        return False
    for key in keys:
        value = record.get(key)
        if value is None:
            continue
        vn = norm(value)
        if vn and (qn == vn or qn in vn):
            return True
    for value in record.get("alternate_ids") or []:
        vn = norm(value)
        if vn and qn == vn:
            return True
    return False


def resolve_cinemas(cinemas: list[dict[str, Any]], query: str | None) -> list[dict[str, Any]]:
    if query is None:
        return cinemas
    qn = norm(query)
    if not qn:
        return []
    exact = [
        c for c in cinemas
        if qn in {norm(c.get("id")), norm(c.get("slug")), norm(c.get("name"))}
    ]
    if exact:
        return exact
    return [c for c in cinemas if matches_query(c, query, ("name", "slug", "id", "city", "region", "address"))]


def filter_region(cinemas: list[dict[str, Any]], region: str | None) -> list[dict[str, Any]]:
    if region is None:
        return cinemas
    if not norm(region):
        return []
    return [c for c in cinemas if matches_query(c, region, ("region", "city", "suburb", "address", "name"))]


class EventCinemaParser(HTMLParser):
    def __init__(self, chain: str, base: str) -> None:
        super().__init__()
        self.chain = chain
        self.base = base
        self.cinemas: list[dict[str, Any]] = []
        self._seen: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        data = {k: v for k, v in attrs if v is not None}
        cid = (data.get("data-id") or "").strip()
        name = (data.get("data-name") or "").strip()
        url = (data.get("data-url") or "").strip()
        if not cid or not name or not url or cid in self._seen:
            return
        self._seen.add(cid)
        self.cinemas.append({
            "chain": self.chain,
            "id": str(cid),
            "code": data.get("data-code"),
            "name": name,
            "slug": url.rsplit("/", 1)[-1],
            "short_name": data.get("data-shortname") or None,
            "region": None,
            "city": None,
            "address": None,
            "latitude": _optional_float(data.get("data-lat"), self.chain, "data-lat"),
            "longitude": _optional_float(data.get("data-long"), self.chain, "data-long"),
            "source_url": abs_url(self.base, url),
        })


def event_config(chain: str) -> tuple[str, str]:
    if chain == "rialto":
        return RIALTO_BASE, "Rialto"
    return EVENT_BASE, "Event Cinemas"


def parse_event_cinemas(chain: str, html_text: str) -> list[dict[str, Any]]:
    base, _ = event_config(chain)
    if not isinstance(html_text, str) or not html_text.strip():
        raise _schema_error(chain, "empty /Cinemas HTML response")
    parser = EventCinemaParser(chain, base)
    parser.feed(html_text)
    if not parser.cinemas:
        raise _schema_error(chain, "no cinema entries found in /Cinemas HTML")
    return parser.cinemas


def event_cinemas(chain: str) -> list[dict[str, Any]]:
    base, _ = event_config(chain)
    html_text = request_text(base + "/Cinemas", headers={"Referer": base + "/"})
    return parse_event_cinemas(chain, html_text)


def event_bundle(chain: str, date: str, cinemas: list[dict[str, Any]]) -> dict[str, Any]:
    base, _ = event_config(chain)
    ids = [c["id"] for c in cinemas]
    if not ids:
        return {"Movies": [], "Dates": [], "SelectedDate": date, "CinemaIds": []}
    payload = request_json(
        base + "/Cinemas/GetSessions",
        params={"cinemaIds": ids, "date": date},
        headers={"X-Requested-With": "XMLHttpRequest", "Referer": base + "/Cinemas"},
    )
    payload_dict = _require_dict(payload, chain, "sessions response")
    success = payload_dict.get("Success")
    if not isinstance(success, bool):
        raise _schema_error(chain, "missing boolean Success field in sessions response")
    if not success:
        raise CliError(f"{chain}: sessions endpoint returned unsuccessful response", code=EXIT_UPSTREAM_UNAVAILABLE)
    data = _require_dict(payload_dict.get("Data"), chain, "sessions Data")
    if "Movies" not in data:
        raise _schema_error(chain, "missing Movies key in sessions Data")
    _require_list(data["Movies"], chain, "sessions Data.Movies")
    if data.get("Dates") is not None:
        _require_list(data["Dates"], chain, "sessions Data.Dates")
    return data


def parse_event_movies(chain: str, bundle: dict[str, Any]) -> list[dict[str, Any]]:
    base, label = event_config(chain)
    bundle_dict = _require_dict(bundle, chain, "sessions bundle")
    if "Movies" not in bundle_dict:
        raise _schema_error(chain, "missing Movies key in sessions bundle")
    raw_movies = _require_list(bundle_dict["Movies"], chain, "Movies")
    movies = []
    for raw_m in raw_movies:
        m = _require_dict(raw_m, chain, "movie item")
        raw_cinema_models = _optional_list(m.get("CinemaModels"), chain, "movie CinemaModels")
        cinema_models = [_require_dict(cm, chain, "cinema model") for cm in raw_cinema_models]
        sessions_count = sum(
            len(_optional_list(cm.get("Sessions"), chain, "cinema Sessions"))
            for cm in cinema_models
        )
        raw_genres = _optional_list(m.get("MovieGenres"), chain, "MovieGenres")
        genres = []
        for g in raw_genres:
            g_dict = _require_dict(g, chain, "MovieGenres item")
            g_name = _optional_str(g_dict.get("Name"), chain, "MovieGenres Name")
            if g_name:
                genres.append(g_name)
        cinema_ids = [_id_str(x, chain, "CinemaIds item") for x in _optional_list(m.get("CinemaIds"), chain, "CinemaIds")]
        alt_ids = [
            val for val in (
                _id_str(m.get("MovieCode"), chain, "MovieCode"),
                _id_str(m.get("HOCode"), chain, "HOCode"),
                _id_str(m.get("AbsoluteId"), chain, "AbsoluteId"),
            )
            if val
        ]
        movies.append({
            "chain": chain,
            "id": _id_str(m.get("Id"), chain, "movie Id"),
            "alternate_ids": alt_ids,
            "title": _optional_str(m.get("Name"), chain, "movie Name") or "",
            "rating": _optional_str(m.get("Rating"), chain, "movie Rating"),
            "runtime_minutes": _optional_int(m.get("RunningTime"), chain, "RunningTime"),
            "genres": genres,
            "first_session": _optional_str(m.get("FirstSession"), chain, "FirstSession"),
            "last_session": _optional_str(m.get("LastSession"), chain, "LastSession"),
            "cinema_ids": cinema_ids,
            "cinemas": [
                cm_name
                for cm in cinema_models
                if (cm_name := _optional_str(cm.get("Name"), chain, "cinema Name"))
            ],
            "sessions_count": sessions_count,
            "poster_url": _optional_str(m.get("PosterUrl"), chain, "PosterUrl")
            or _optional_str(m.get("LargePosterUrl"), chain, "LargePosterUrl"),
            "source_url": abs_url(base, _optional_str(m.get("MovieUrl"), chain, "MovieUrl")),
            "source": label,
        })
    return movies


def parse_event_sessions(chain: str, bundle: dict[str, Any]) -> list[dict[str, Any]]:
    base, label = event_config(chain)
    bundle_dict = _require_dict(bundle, chain, "sessions bundle")
    if "Movies" not in bundle_dict:
        raise _schema_error(chain, "missing Movies key in sessions bundle")
    raw_movies = _require_list(bundle_dict["Movies"], chain, "Movies")
    sessions = []
    for raw_m in raw_movies:
        m = _require_dict(raw_m, chain, "movie item")
        movie_id = _id_str(m.get("Id"), chain, "movie Id")
        movie_title = _optional_str(m.get("Name"), chain, "movie Name") or ""
        alt_ids = [
            val for val in (
                _id_str(m.get("MovieCode"), chain, "MovieCode"),
                _id_str(m.get("HOCode"), chain, "HOCode"),
                _id_str(m.get("AbsoluteId"), chain, "AbsoluteId"),
            )
            if val
        ]
        for raw_cm in _optional_list(m.get("CinemaModels"), chain, "movie CinemaModels"):
            cm = _require_dict(raw_cm, chain, "cinema model")
            cm_id = _id_str(cm.get("Id"), chain, "cinema Id")
            cm_name = _optional_str(cm.get("Name"), chain, "cinema Name") or ""
            for raw_s in _optional_list(cm.get("Sessions"), chain, "cinema Sessions"):
                s = _require_dict(raw_s, chain, "session item")
                attrs = []
                for attr in _optional_list(s.get("Attributes"), chain, "session Attributes"):
                    attr_dict = _require_dict(attr, chain, "session Attribute item")
                    label_val = _optional_str(attr_dict.get("Code"), chain, "Attribute Code") or _optional_str(
                        attr_dict.get("Name"), chain, "Attribute Name"
                    )
                    if label_val:
                        attrs.append(label_val)
                sid = _id_str(s.get("Id"), chain, "session Id")
                start_time = _optional_str(s.get("StartTime"), chain, "StartTime")
                sessions.append({
                    "chain": chain,
                    "id": sid,
                    "movie_id": movie_id,
                    "alternate_movie_ids": alt_ids,
                    "movie_title": movie_title,
                    "cinema_id": _id_str(s.get("CinemaId"), chain, "CinemaId") or cm_id,
                    "cinema_name": cm_name,
                    "start_time": start_time,
                    "date": (start_time or "")[:10],
                    "screen_name": _optional_str(s.get("ScreenName"), chain, "ScreenName"),
                    "screen_type": _optional_str(s.get("ScreenTypeName"), chain, "ScreenTypeName")
                    or _optional_str(s.get("ScreenType"), chain, "ScreenType"),
                    "attributes": attrs,
                    "seats_available": _optional_int(s.get("SeatsAvailable"), chain, "SeatsAvailable"),
                    "booking_url": _optional_str(s.get("BookingUrl"), chain, "BookingUrl")
                    or abs_url(base, f"/Orders/Tickets#sessionId={sid}"),
                    "source": label,
                })
    return sessions


def hoyts_json(path: str) -> Any:
    return request_json(HOYTS_API + "/" + path.lstrip("/"), headers={"Origin": HOYTS_WEB, "Referer": HOYTS_WEB + "/"})


def hoyts_cinemas(chain: str = "hoyts") -> list[dict[str, Any]]:
    raw_cinemas = _require_list(hoyts_json("cinemas"), chain, "cinemas response")
    cinemas = []
    for raw_c in raw_cinemas:
        c = _require_dict(raw_c, chain, "cinema item")
        address = _optional_dict(c.get("address"), chain, "cinema address")
        city = _optional_str(address.get("city"), chain, "address.city")
        suburb = _optional_str(c.get("suburb"), chain, "cinema suburb")
        street = _optional_str(c.get("street"), chain, "cinema street")
        cid = _id_str(c.get("id"), chain, "cinema id")
        name = _optional_str(c.get("name"), chain, "cinema name") or ""
        if not cid or not name:
            raise _schema_error(chain, "cinema item missing id or name")
        item = {
            "chain": chain,
            "id": cid,
            "code": _optional_str(c.get("loyaltyCode"), chain, "loyaltyCode"),
            "name": name,
            "slug": _optional_str(c.get("slug"), chain, "cinema slug") or "",
            "region": city or suburb,
            "city": city,
            "suburb": suburb,
            "address": ", ".join(x for x in [street, suburb, city] if x),
            "latitude": _optional_float(c.get("latitude"), chain, "latitude"),
            "longitude": _optional_float(c.get("longitude"), chain, "longitude"),
            "features": _optional_list(c.get("features"), chain, "cinema features"),
            "source_url": abs_url(HOYTS_WEB, _optional_str(c.get("link"), chain, "cinema link")),
        }
        cinemas.append(item)
    if chain == "berkley":
        cinemas = [c for c in cinemas if c["id"] == "1013" or norm(c["name"]) == "berkeleymissionbay"]
        for c in cinemas:
            c["chain"] = "berkley"
    return cinemas


def hoyts_movies(chain: str = "hoyts") -> list[dict[str, Any]]:
    raw_movies = _require_list(hoyts_json("movies/now-showing"), chain, "movies response")
    movies = []
    for raw_m in raw_movies:
        m = _require_dict(raw_m, chain, "movie item")
        vista_raw = m.get("vistaId")
        if vista_raw is not None and (isinstance(vista_raw, bool) or not isinstance(vista_raw, (str, int))):
            raise _schema_error(chain, f"invalid vistaId type: {type(vista_raw).__name__}")
        vista_ids = [x.strip() for x in str(vista_raw or "").split(",") if x.strip()]
        rating_raw = m.get("rating")
        if isinstance(rating_raw, dict):
            rating = _optional_str(rating_raw.get("id"), chain, "rating.id")
        elif rating_raw is None or isinstance(rating_raw, str):
            rating = rating_raw
        else:
            raise _schema_error(chain, f"invalid rating type: {type(rating_raw).__name__}")
        runtime_dict = _optional_dict(m.get("runtime"), chain, "movie runtime")
        duration_raw = m.get("duration") if m.get("duration") is not None else runtime_dict.get("minutes")
        movies.append({
            "chain": chain,
            "id": _id_str(m.get("id"), chain, "movie id"),
            "alternate_ids": vista_ids,
            "title": _optional_str(m.get("name"), chain, "movie name") or "",
            "slug": _optional_str(m.get("slug"), chain, "movie slug") or "",
            "rating": rating,
            "runtime_minutes": _optional_int(duration_raw, chain, "duration"),
            "genres": _optional_list(m.get("genres"), chain, "movie genres"),
            "first_session": None,
            "last_session": None,
            "cinema_ids": [],
            "cinemas": [],
            "sessions_count": None,
            "poster_url": abs_url("https://imgix.hoyts.com.au/", _optional_str(m.get("posterImage"), chain, "posterImage")),
            "source_url": abs_url(HOYTS_WEB, _optional_str(m.get("link"), chain, "movie link")),
            "source": "HOYTS Berkeley" if chain == "berkley" else "HOYTS",
        })
    return movies


def hoyts_sessions(cinema_ids: list[str] | None = None, chain: str = "hoyts") -> list[dict[str, Any]]:
    raw: list[Any] = []
    if cinema_ids:
        for cid in cinema_ids:
            raw.extend(_require_list(hoyts_json(f"sessions/{urllib.parse.quote(cid)}"), chain, f"sessions/{cid} response"))
    else:
        raw = _require_list(hoyts_json("sessions"), chain, "sessions response")
    cinema_lookup = {c["id"]: c for c in hoyts_cinemas(chain)}
    sessions = []
    for raw_s in raw:
        s = _require_dict(raw_s, chain, "session item")
        cid = _id_str(s.get("cinemaId"), chain, "session cinemaId")
        start = _optional_str(s.get("date"), chain, "session date")
        tags_raw = s.get("allTags") if s.get("allTags") is not None else s.get("originalTags")
        sessions.append({
            "chain": chain,
            "id": _id_str(s.get("id"), chain, "session id"),
            "movie_id": _id_str(s.get("movieId"), chain, "session movieId"),
            "alternate_movie_ids": [],
            "movie_title": None,
            "cinema_id": cid,
            "cinema_name": (cinema_lookup.get(cid) or {}).get("name"),
            "start_time": start,
            "date": (start or "")[:10],
            "screen_name": _optional_str(s.get("screenName"), chain, "screenName"),
            "screen_type": _optional_str(s.get("typeId"), chain, "typeId"),
            "attributes": _optional_list(tags_raw, chain, "session tags"),
            "seats_available": None,
            "booking_url": abs_url(HOYTS_WEB, _optional_str(s.get("link"), chain, "session link")),
            "disabled": bool(s.get("disabled")),
            "sold_out": bool(s.get("soldOut")),
            "selling_fast": bool(s.get("sellingFast")),
            "source": "HOYTS Berkeley" if chain == "berkley" else "HOYTS",
        })
    movies = hoyts_movies(chain)
    by_vista: dict[str, dict[str, Any]] = {}
    for m in movies:
        for vid in m.get("alternate_ids") or []:
            by_vista[str(vid)] = m
    for s in sessions:
        m = by_vista.get(s["movie_id"])
        if m:
            s["movie_title"] = m["title"]
            s["alternate_movie_ids"] = [m["id"], m.get("slug"), *(m.get("alternate_ids") or [])]
    return sessions


def reading_token(*, force_refresh: bool = False) -> str:
    global _READING_TOKEN_CACHE
    if not force_refresh and _READING_TOKEN_CACHE:
        return _READING_TOKEN_CACHE
    payload = request_json(READING_API + "/settings/2", headers={"Referer": READING_WEB + "/"})
    payload_dict = _require_dict(payload, "reading", "settings response")
    data = _require_dict(payload_dict.get("data"), "reading", "settings data")
    settings = _require_dict(data.get("settings"), "reading", "settings.settings")
    token = settings.get("token")
    if not isinstance(token, str) or not token.strip():
        raise _schema_error("reading", "missing non-empty public settings token")
    _READING_TOKEN_CACHE = token
    return token


def reading_json(path: str, params: dict[str, Any] | None = None) -> Any:
    token = reading_token()
    return request_json(
        READING_API + "/" + path.lstrip("/"),
        params=params,
        headers={"Authorization": f"Bearer {token}", "Origin": READING_WEB, "Referer": READING_WEB + "/"},
    )


def reading_cinemas() -> list[dict[str, Any]]:
    raw_cinemas = _require_list(reading_json("getcinemas", {"countryId": "2"}), "reading", "getcinemas response")
    cinemas = []
    for raw_c in raw_cinemas:
        c = _require_dict(raw_c, "reading", "cinema item")
        slug = _optional_str(c.get("slug"), "reading", "cinema slug") or ""
        name = _optional_str(c.get("name"), "reading", "cinema name") or ""
        if not (slug or name):
            raise _schema_error("reading", "cinema item missing slug and name")
        city = _optional_str(c.get("city"), "reading", "cinema city")
        state = _optional_str(c.get("state"), "reading", "cinema state")
        address = _optional_str(c.get("address"), "reading", "cinema address")
        amenities = []
        for a in _optional_list(c.get("amenities"), "reading", "cinema amenities"):
            a_dict = _require_dict(a, "reading", "amenity item")
            title = _optional_str(a_dict.get("Title"), "reading", "amenity Title")
            if title:
                amenities.append(title)
        cinemas.append({
            "chain": "reading",
            "id": slug or name,
            "code": None,
            "name": name,
            "slug": slug,
            "region": state,
            "city": city,
            "suburb": city,
            "address": ", ".join(x for x in [address, city, state] if x),
            "latitude": _optional_float(c.get("latitude"), "reading", "latitude"),
            "longitude": _optional_float(c.get("longitude"), "reading", "longitude"),
            "features": amenities,
            "source_url": abs_url(READING_WEB, f"/cinemas/{slug}"),
        })
    return cinemas


def reading_sessions(
    cinema_ids: list[str] | None = None,
    *,
    cinemas: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    all_cinemas = cinemas if cinemas is not None else reading_cinemas()
    selected = [c for c in all_cinemas if not cinema_ids or c["id"] in cinema_ids or c["slug"] in cinema_ids]
    sessions: list[dict[str, Any]] = []
    for cinema in selected:
        raw = _require_list(
            reading_json("films", {"countryId": "2", "cinemaId": cinema["id"], "status": "nowShowing", "sort": "true"}),
            "reading",
            f"films response for {cinema['id']}",
        )
        for raw_s in raw:
            s = _require_dict(raw_s, "reading", "film session item")
            movie_id = _id_str(s.get("movieId"), "reading", "movieId")
            group_id = _id_str(s.get("movieGroupId"), "reading", "movieGroupId")
            session_id = _id_str(s.get("sessionId"), "reading", "sessionId")
            start = _optional_str(s.get("showDateTime"), "reading", "showDateTime")
            biz_date = _optional_str(s.get("bussinessDate"), "reading", "bussinessDate")
            attrs_raw = _optional_str(s.get("sessionAttributes"), "reading", "sessionAttributes")
            image = _optional_str(s.get("image"), "reading", "image")
            sessions.append({
                "chain": "reading",
                "id": session_id,
                "movie_id": movie_id,
                "alternate_movie_ids": [group_id],
                "movie_title": _optional_str(s.get("movieName"), "reading", "movieName") or "",
                "cinema_id": _id_str(s.get("cinemaId"), "reading", "cinemaId") or cinema["id"],
                "cinema_name": _optional_str(s.get("cinemaName"), "reading", "cinemaName") or cinema["name"],
                "start_time": start,
                "date": (start or biz_date or "")[:10],
                "screen_name": _optional_str(s.get("screenName"), "reading", "screenName"),
                "screen_type": attrs_raw,
                "attributes": [x.strip() for x in (attrs_raw or "").split(",") if x.strip()],
                "seats_available": _optional_int(s.get("availableSeats"), "reading", "availableSeats"),
                "booking_url": abs_url(READING_WEB, f"/cinemas/{cinema['slug']}/sessions/{session_id}/{movie_id}"),
                "rating": None,
                "runtime_minutes": _optional_int(s.get("movieDuration"), "reading", "movieDuration"),
                "poster_url": abs_url("https://d2apwscfoijj3f.cloudfront.net/wpdata/images/", f"{image}-m.jpg") if image else None,
                "source": "Reading Cinemas",
            })
    return sessions


def reading_movies(
    cinema_ids: list[str] | None = None,
    date: str | None = None,
    *,
    cinemas: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    sessions = reading_sessions(cinema_ids, cinemas=cinemas)
    if date:
        sessions = [s for s in sessions if s.get("date") == date]
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for s in sessions:
        key = (s.get("movie_id") or "", s.get("movie_title") or "")
        if key not in out:
            out[key] = {
                "chain": "reading",
                "id": s.get("movie_id"),
                "alternate_ids": s.get("alternate_movie_ids") or [],
                "title": s.get("movie_title"),
                "slug": None,
                "rating": s.get("rating"),
                "runtime_minutes": s.get("runtime_minutes"),
                "genres": [],
                "first_session": s.get("start_time"),
                "last_session": s.get("start_time"),
                "cinema_ids": [],
                "cinemas": [],
                "sessions_count": 0,
                "poster_url": s.get("poster_url"),
                "source_url": abs_url(READING_WEB, f"/movies/details/{s.get('cinema_id')}/{(s.get('alternate_movie_ids') or [''])[0]}"),
                "source": "Reading Cinemas",
            }
        m = out[key]
        m["sessions_count"] += 1
        if s.get("cinema_id") not in m["cinema_ids"]:
            m["cinema_ids"].append(s.get("cinema_id"))
        if s.get("cinema_name") not in m["cinemas"]:
            m["cinemas"].append(s.get("cinema_name"))
        if s.get("start_time") and (not m["first_session"] or s["start_time"] < m["first_session"]):
            m["first_session"] = s["start_time"]
        if s.get("start_time") and (not m["last_session"] or s["start_time"] > m["last_session"]):
            m["last_session"] = s["start_time"]
    return list(out.values())


def chain_cinemas(chain: str) -> list[dict[str, Any]]:
    if chain in ("event", "rialto"):
        return event_cinemas(chain)
    if chain in ("hoyts", "berkley"):
        return hoyts_cinemas(chain)
    if chain == "reading":
        return reading_cinemas()
    raise CliError(f"unsupported chain: {chain}")


def sessions_for_chain(chain: str, *, date: str, cinema: str | None) -> list[dict[str, Any]]:
    cinemas = resolve_cinemas(chain_cinemas(chain), "Berkeley Mission Bay" if chain == "berkley" and not cinema else cinema)
    if cinema is not None and not cinemas:
        return []
    if chain in ("event", "rialto"):
        bundle = event_bundle(chain, date, cinemas)
        return parse_event_sessions(chain, bundle)
    if chain in ("hoyts", "berkley"):
        sessions = hoyts_sessions([c["id"] for c in cinemas] if cinemas else None, chain)
        return [s for s in sessions if s.get("date") == date]
    if chain == "reading":
        sessions = reading_sessions([c["id"] for c in cinemas] if cinemas else None, cinemas=cinemas)
        return [s for s in sessions if s.get("date") == date]
    raise CliError(f"unsupported chain: {chain}")


def movies_for_chain(chain: str, *, date: str | None, cinema: str | None) -> tuple[list[dict[str, Any]], str | None]:
    cinemas = resolve_cinemas(chain_cinemas(chain), "Berkeley Mission Bay" if chain == "berkley" and not cinema else cinema)
    if cinema is not None and not cinemas:
        return [], date
    if chain in ("event", "rialto"):
        selected_date = date or nz_today()
        bundle = event_bundle(chain, selected_date, cinemas)
        movies = parse_event_movies(chain, bundle)
        if not movies and not date and bundle.get("Dates"):
            next_date = _optional_str(bundle["Dates"][0], chain, "Data.Dates[0]")
            if next_date:
                selected_date = next_date
                bundle = event_bundle(chain, selected_date, cinemas)
                movies = parse_event_movies(chain, bundle)
        return movies, selected_date
    if chain in ("hoyts", "berkley"):
        movies = hoyts_movies(chain)
        if cinemas or date:
            sessions = hoyts_sessions([c["id"] for c in cinemas] if cinemas else None, chain)
            if date:
                sessions = [s for s in sessions if s.get("date") == date]
            active_ids = {s["movie_id"] for s in sessions}
            movies = [m for m in movies if active_ids.intersection(set(m.get("alternate_ids") or []))]
            counts: dict[str, int] = {}
            cinema_names: dict[str, set[str]] = {}
            for s in sessions:
                counts[s["movie_id"]] = counts.get(s["movie_id"], 0) + 1
                cinema_names.setdefault(s["movie_id"], set()).add(s.get("cinema_name") or "")
            for m in movies:
                ids = set(m.get("alternate_ids") or [])
                m["sessions_count"] = sum(counts.get(i, 0) for i in ids)
                m["cinemas"] = sorted({name for i in ids for name in cinema_names.get(i, set()) if name})
        return movies, date
    if chain == "reading":
        movies = reading_movies([c["id"] for c in cinemas] if cinemas else None, date, cinemas=cinemas)
        return movies, date
    raise CliError(f"unsupported chain: {chain}")


def movie_matches_session(session: dict[str, Any], movie_id: str) -> bool:
    qn = norm(movie_id)
    if not qn:
        return False
    values = [session.get("movie_id"), session.get("movie_title"), session.get("id")]
    values.extend(session.get("alternate_movie_ids") or [])
    for v in values:
        vn = norm(v)
        if not vn:
            continue
        if qn == vn or (qn in vn and len(qn) >= 4):
            return True
    return False


def emit(data: Any, as_json: bool, render) -> None:
    if as_json:
        print(json.dumps(data, indent=2, sort_keys=False, allow_nan=False))
    else:
        print(render())


def _aggregate_error_code(codes: list[int]) -> int:
    unique = set(codes)
    if unique == {EXIT_BLOCKED}:
        return EXIT_BLOCKED
    if EXIT_SCHEMA_FAILURE in unique:
        return EXIT_SCHEMA_FAILURE
    if EXIT_UPSTREAM_UNAVAILABLE in unique:
        return EXIT_UPSTREAM_UNAVAILABLE
    return codes[0] if codes else EXIT_UPSTREAM_UNAVAILABLE


def collect(chains: list[str], strict_chain: bool, fn) -> tuple[list[Any], list[dict[str, str]]]:
    rows: list[Any] = []
    errors: list[dict[str, str]] = []
    error_codes: list[int] = []
    for chain in chains:
        try:
            result = fn(chain)
            if isinstance(result, list):
                rows.extend(result)
            else:
                rows.append(result)
        except CliError as e:
            if strict_chain:
                raise
            errors.append({"chain": chain, "error": str(e)})
            error_codes.append(e.code)
    if chains and len(errors) == len(chains):
        summary = "; ".join(f"{e['chain']}: {e['error']}" for e in errors)
        raise CliError(f"all {len(chains)} chains failed: {summary}", code=_aggregate_error_code(error_codes))
    return rows, errors


def cmd_cinemas(args: argparse.Namespace) -> None:
    chains = selected_chains(args.chain)
    rows, errors = collect(chains, args.chain is not None, lambda c: filter_region(chain_cinemas(c), args.region))
    rows = sorted(rows, key=lambda c: (c.get("chain") or "", c.get("name") or ""))
    data = {"count": len(rows), "chains": chains, "region": args.region, "errors": errors, "cinemas": rows}

    def render() -> str:
        lines = [f"cinemas: {len(rows)} locations"]
        for c in rows:
            bits = [c.get("city") or c.get("region"), c.get("address")]
            lines.append(f"{c['chain']:>7}  {c.get('id')}  {c.get('name')}")
            detail = " | ".join(str(x) for x in bits if x)
            if detail:
                lines.append(f"         {detail}")
        if errors:
            lines.append("")
            lines.extend(f"{e['chain']}: {e['error']}" for e in errors)
        return "\n".join(lines)

    emit(data, args.json, render)


def cmd_movies(args: argparse.Namespace) -> None:
    chains = selected_chains(args.chain)
    all_movies: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    error_codes: list[int] = []
    dates_used: dict[str, str | None] = {}
    for chain in chains:
        try:
            movies, used_date = movies_for_chain(chain, date=args.date, cinema=args.cinema)
            dates_used[chain] = used_date
            all_movies.extend(movies)
        except CliError as e:
            if args.chain:
                raise
            errors.append({"chain": chain, "error": str(e)})
            error_codes.append(e.code)
    if chains and len(errors) == len(chains):
        summary = "; ".join(f"{e['chain']}: {e['error']}" for e in errors)
        raise CliError(f"all {len(chains)} chains failed: {summary}", code=_aggregate_error_code(error_codes))
    if args.limit:
        all_movies = all_movies[: args.limit]
    data = {
        "count": len(all_movies),
        "chains": chains,
        "cinema": args.cinema,
        "date": args.date,
        "dates_used": dates_used,
        "errors": errors,
        "movies": all_movies,
    }

    def render() -> str:
        label = f" at {args.cinema}" if args.cinema else ""
        lines = [f"movies{label}: {len(all_movies)}"]
        for m in all_movies:
            details = []
            if m.get("rating"):
                details.append(str(m["rating"]))
            if m.get("runtime_minutes"):
                details.append(f"{m['runtime_minutes']} min")
            if m.get("sessions_count") is not None:
                details.append(f"{m['sessions_count']} sessions")
            lines.append(f"{m['chain']:>7}  {m.get('id')}  {m.get('title')}")
            if details:
                lines.append(f"         {' | '.join(details)}")
        if errors:
            lines.append("")
            lines.extend(f"{e['chain']}: {e['error']}" for e in errors)
        return "\n".join(lines)

    emit(data, args.json, render)


def cmd_sessions(args: argparse.Namespace) -> None:
    date = args.date or nz_today()
    chains = selected_chains(args.chain)
    rows, errors = collect(
        chains,
        args.chain is not None,
        lambda c: [s for s in sessions_for_chain(c, date=date, cinema=args.cinema) if movie_matches_session(s, args.movie_id)],
    )
    rows = sorted(rows, key=lambda s: (s.get("start_time") or "", s.get("chain") or ""))
    if args.limit:
        rows = rows[: args.limit]
    data = {
        "movie_id": args.movie_id,
        "date": date,
        "cinema": args.cinema,
        "count": len(rows),
        "chains": chains,
        "errors": errors,
        "sessions": rows,
    }

    def render() -> str:
        lines = [f"sessions for {args.movie_id} on {date}: {len(rows)}"]
        for s in rows:
            time_label = str(s.get("start_time") or "").replace("T", " ")
            screen = " | ".join(str(x) for x in [s.get("cinema_name"), s.get("screen_type"), s.get("screen_name")] if x)
            title = s.get("movie_title") or s.get("movie_id")
            lines.append(f"{s['chain']:>7}  {time_label}  {title}")
            if screen:
                lines.append(f"         {screen}")
        if errors:
            lines.append("")
            lines.extend(f"{e['chain']}: {e['error']}" for e in errors)
        return "\n".join(lines)

    emit(data, args.json, render)


def cmd_nowplaying(args: argparse.Namespace) -> None:
    date = args.date or nz_today()
    chains = selected_chains(args.chain)
    rows, errors = collect(chains, args.chain is not None, lambda c: sessions_for_chain(c, date=date, cinema=args.cinema))
    rows = sorted(rows, key=lambda s: (s.get("cinema_name") or "", s.get("start_time") or ""))
    if args.limit:
        rows = rows[: args.limit]
    data = {
        "date": date,
        "cinema": args.cinema,
        "count": len(rows),
        "chains": chains,
        "errors": errors,
        "sessions": rows,
    }

    def render() -> str:
        label = f" at {args.cinema}" if args.cinema else ""
        lines = [f"now playing{label} on {date}: {len(rows)} sessions"]
        for s in rows:
            time_label = str(s.get("start_time") or "").replace("T", " ")
            title = s.get("movie_title") or s.get("movie_id")
            lines.append(f"{s['chain']:>7}  {time_label}  {title}")
            lines.append(f"         {s.get('cinema_name') or s.get('cinema_id')} | {s.get('screen_type') or '-'}")
        if errors:
            lines.append("")
            lines.extend(f"{e['chain']}: {e['error']}" for e in errors)
        return "\n".join(lines)

    emit(data, args.json, render)


def positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a positive integer")
    if value <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return value


def valid_date(raw: str) -> str:
    try:
        datetime.strptime(raw, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD")
    return raw


def non_empty_filter(raw: str) -> str:
    if not norm(raw):
        raise argparse.ArgumentTypeError("filter must contain at least one letter or digit")
    return raw


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Query live NZ cinema movies, locations, and showtimes.")
    parser.add_argument("--version", action="version", version="nz-cinemas 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)

    cinemas_p = sub.add_parser("cinemas", help="list cinema locations")
    cinemas_p.add_argument("--chain", choices=CHAIN_CHOICES, help="filter chain")
    cinemas_p.add_argument("--region", type=non_empty_filter, help="filter by city, island, region, or address text")
    cinemas_p.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    cinemas_p.set_defaults(func=cmd_cinemas)

    movies_p = sub.add_parser("movies", help="list current movies playing")
    movies_p.add_argument("--chain", choices=CHAIN_CHOICES, help="filter chain")
    movies_p.add_argument("--cinema", type=non_empty_filter, help="filter by cinema name, slug, or id")
    movies_p.add_argument("--date", type=valid_date, help="filter to sessions on YYYY-MM-DD where supported")
    movies_p.add_argument("--limit", type=positive_int, help="limit rows returned")
    movies_p.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    movies_p.set_defaults(func=cmd_movies)

    sessions_p = sub.add_parser("sessions", help="show sessions for a movie id, title, slug, or source alternate id")
    sessions_p.add_argument("movie_id", type=non_empty_filter, help="movie id, title text, slug, or alternate source id")
    sessions_p.add_argument("--chain", choices=CHAIN_CHOICES, help="filter chain")
    sessions_p.add_argument("--date", type=valid_date, help="session date YYYY-MM-DD, defaults to today in New Zealand")
    sessions_p.add_argument("--cinema", type=non_empty_filter, help="filter by cinema name, slug, or id")
    sessions_p.add_argument("--limit", type=positive_int, help="limit rows returned")
    sessions_p.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    sessions_p.set_defaults(func=cmd_sessions)

    now_p = sub.add_parser("nowplaying", help="show sessions playing on a date, optionally at a cinema")
    now_p.add_argument("--chain", choices=CHAIN_CHOICES, help="filter chain")
    now_p.add_argument("--cinema", type=non_empty_filter, help="filter by cinema name, slug, or id")
    now_p.add_argument("--date", type=valid_date, help="session date YYYY-MM-DD, defaults to today in New Zealand")
    now_p.add_argument("--limit", type=positive_int, help="limit rows returned")
    now_p.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    now_p.set_defaults(func=cmd_nowplaying)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    started = time.perf_counter()
    clear_reading_token_cache()
    try:
        args.func(args)
    except CliError as e:
        die(str(e), code=e.code)
    finally:
        clear_reading_token_cache()
        _ = started


if __name__ == "__main__":
    main()
