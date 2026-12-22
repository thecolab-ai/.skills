#!/usr/bin/env python3
"""Totals from NZTA open data: the vehicle register, road user charges and driver licences."""
from __future__ import annotations

import argparse
import calendar
import difflib
import json
import pathlib
import re
import sys
import unicodedata
import urllib.parse
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope  # noqa: E402

CATALOGUE_URL = "https://opendata-nzta.opendata.arcgis.com/"
ITEM_URL = "https://www.arcgis.com/sharing/rest/content/items/"
SERVICE_ROOT = "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/"
ALLOWED_HOSTS = frozenset({"www.arcgis.com", "services.arcgis.com"})
PUBLISHER = "NZ Transport Agency Waka Kotahi"
LICENCE = "CC BY 4.0"
USER_AGENT = "TheColabSkills/1.0 (+https://github.com/thecolab-ai/.skills)"
# A filter the server has not cached scans six million rows, which took 14 to 48 s when tested.
TIMEOUT_SECONDS = 60
MAX_RESPONSE_BYTES = 5_000_000
DEFAULT_TOP = 50
MAX_TOP = 500
# Register breakdowns leave out groups smaller than this, so no row can describe one vehicle.
MIN_GROUP = 5
STALE_DAYS = 75
MONTHS = list(calendar.month_name)[1:]
NOT_RECORDED = "not recorded"

# Service names go stale ("MVR_Mar26" holds November data), so each is found through its item ID.
# `fields` is the only list of columns any query may use. The register also publishes partial VINs,
# chassis and engine numbers, postcodes and free-text codes: they are left out on purpose.
DATASETS: dict[str, dict[str, Any]] = {
    "register": {
        "title": "Motor Vehicle Register", "item": "7b4df667d5014f1a93e6050b31d18407",
        "fields": {"make": "MAKE", "model": "MODEL", "year": "VEHICLE_YEAR", "fuel": "MOTIVE_POWER",
                   "council": "TLA", "type": "VEHICLE_TYPE", "import-status": "IMPORT_STATUS",
                   "registration-year": "FIRST_NZ_REGISTRATION_YEAR",
                   "registration-month": "FIRST_NZ_REGISTRATION_MONTH"},
        "measures": {},
    },
    "ruc": {
        "title": "Road User Charges - Monthly Summary", "item": "8a0e6bca43514c9eb0155cdbf4bc18ab",
        "fields": {"year": "rucYear", "month": "rucMonth", "region": "region", "council": "territorialAuthority",
                   "fuel": "motivePower", "type": "vehicleType", "licence-type": "licenceType",
                   "weight": "rucWeightGroup"},
        "measures": {"km_purchased": "totalKmPurchased", "licences_purchased": "rucLicencesPurchased",
                     "amount_purchased_nzd": "totalAmountPurchased"},
    },
    "licences": {
        "title": "Driver Licence Holders", "item": "1df7058b09674aa6b8c65650a1fe057b",
        "fields": {"year": "financialYear", "region": "region", "class": "licenceClass",
                   "stage": "licenceStage", "age": "ageGroup"},
        "measures": {"holders": "licenceCount"},
    },
    "pass-rates": {
        "title": "Driver licence pass rates dataset", "item": "2fad14e7f21f436f97daf6aa427f2bc0",
        "fields": {"year": "testYear", "region": "region", "test": "testType", "age": "ageGroup"},
        "measures": {"tests": "testCount", "passes": "passCount", "fails": "failCount"},
    },
}
TYPE_WORDS = {
    "car": "PASSENGER CAR/VAN", "ute": "GOODS VAN/TRUCK/UTILITY", "truck": "GOODS VAN/TRUCK/UTILITY",
    "van": None, "trailer": "TRAILER/CARAVAN", "caravan": "TRAILER/CARAVAN", "campervan": "MOTOR CARAVAN",
    "motorbike": "MOTORCYCLE",
}
CLASS_WORDS = {"car": "Motor Cars And Light Motor Vehicles", "motorcycle": "Motorcycles, Moped Or Atv"}


class CLIError(Exception):
    def __init__(self, message: str, code: int, *, retry_after: str | None = None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CLIError(message, 2)


def nz_today() -> date:
    return datetime.now(ZoneInfo("Pacific/Auckland")).date()


def get_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    """The only network call. ArcGIS reports most failures inside an HTTP 200 body."""
    full = f"{url}?{urllib.parse.urlencode({**params, 'f': 'json'})}"
    try:
        body, _content_type, _final = nzfetch.fetch_bytes(
            full, timeout=TIMEOUT_SECONDS, accept="application/json", expect_json=True,
            headers={"User-Agent": USER_AGENT}, browser_headers=False,
            allowed_hosts=ALLOWED_HOSTS, max_bytes=MAX_RESPONSE_BYTES)
    except nzfetch.RateLimited as exc:
        raise CLIError("network error: NZTA open data is rate limited", 4, retry_after=exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise CLIError("network error: NZTA open data blocked this request", 4) from exc
    except nzfetch.UnexpectedReply as exc:
        raise CLIError("NZTA open data rejected the request, so its address or layout may have changed", 6) from exc
    except nzfetch.FetchError as exc:
        raise CLIError(f"network error: NZTA open data is unavailable or took over {TIMEOUT_SECONDS} s; "
                       "grouping the whole register is slow, so a narrower filter may help", 5) from exc
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CLIError("NZTA open data returned something other than JSON", 6) from exc
    if not isinstance(payload, dict):
        raise CLIError("NZTA open data returned an unexpected JSON shape", 6)
    if "error" in payload:
        error = payload["error"] if isinstance(payload["error"], dict) else {}
        status = error.get("code")
        if status in (401, 403, 429, 498, 499):
            raise CLIError(f"network error: NZTA open data refused access (ArcGIS error {status})", 4)
        if isinstance(status, int) and status >= 500:
            raise CLIError(f"network error: NZTA open data is unavailable (ArcGIS error {status})", 5)
        raise CLIError(f"NZTA open data rejected the query (ArcGIS error {status}); its layout may have changed", 6)
    return payload


class Layer:
    """One dataset. Every query method returns totals; none can ask for rows."""

    def __init__(self, key: str):
        self.key = key
        self.spec = DATASETS[key]
        self.fields: dict[str, str] = self.spec["fields"]
        item = get_json(ITEM_URL + self.spec["item"], {})
        service = str(item.get("url") or "").rstrip("/")
        if not re.fullmatch(re.escape(SERVICE_ROOT) + r"[A-Za-z0-9_%-]+/FeatureServer", service):
            raise CLIError(f"the {self.spec['title']} item no longer points to an NZTA feature service", 6)
        listing = get_json(service, {})
        children = [*(listing.get("layers") or []), *(listing.get("tables") or [])]
        if len(children) != 1 or not isinstance(children[0].get("id"), int):
            raise CLIError(f"expected one table in {self.spec['title']}, found {len(children)}", 6)
        self.url = f"{service}/{children[0]['id']}"
        info = get_json(self.url, {})
        names = {field.get("name") for field in info.get("fields") or []}
        missing = {*self.fields.values(), *self.spec["measures"].values()} - names
        if missing:
            raise CLIError(f"{self.spec['title']} no longer has: {', '.join(sorted(missing))}", 6)
        edited = (info.get("editingInfo") or {}).get("dataLastEditDate")
        self.edited = (datetime.fromtimestamp(edited / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                       if isinstance(edited, (int, float)) else None)
        self._distinct: dict[str, list[Any]] = {}

    def where(self, filters: dict[str, list[Any]]) -> str:
        clauses = []
        for name, values in filters.items():
            column = self.fields[name]  # KeyError here would be a bug: only listed fields may be filtered.
            quoted = [str(v) if isinstance(v, int) else "'" + str(v).replace("'", "''") + "'" for v in values]
            clauses.append(f"{column} = {quoted[0]}" if len(quoted) == 1 else f"{column} IN ({', '.join(quoted)})")
        return " AND ".join(clauses) or "1=1"

    def totals(self, filters: dict[str, list[Any]], by: list[str], *,
               limit: int | None = None) -> tuple[list[dict[str, Any]], bool]:
        """Grouped totals only. Rebuilds each row from the requested names, so extra columns never pass through.

        Without a limit the server returns every group, up to its own cap, and the flag says if it hit that cap.
        That form is much faster, because sorting defeats the server's precomputed answers.
        """
        measures = self.spec["measures"] or {"vehicles": "OBJECTID"}
        statistic = "sum" if self.spec["measures"] else "count"
        stats = [{"statisticType": statistic, "onStatisticField": column, "outStatisticFieldName": f"total_{i}"}
                 for i, column in enumerate(measures.values())]
        params: dict[str, Any] = {"where": self.where(filters), "outStatistics": json.dumps(stats),
                                  "returnGeometry": "false"}
        if by:
            params["groupByFieldsForStatistics"] = ",".join(self.fields[name] for name in by)
            if limit:
                params["orderByFields"] = "total_0 DESC"
                params["resultRecordCount"] = limit
        payload = get_json(self.url + "/query", params)
        features = payload.get("features")
        if not isinstance(features, list):
            raise CLIError("NZTA open data returned no totals; its layout may have changed", 6)
        if not by and len(features) != 1:
            raise CLIError("NZTA open data returned no overall total", 6)
        if not features and self.count(filters):
            raise CLIError("NZTA open data returned no groups although records match", 6)
        rows = []
        for feature in features:
            attributes = feature.get("attributes") if isinstance(feature, dict) else None
            if not isinstance(attributes, dict):
                raise CLIError("NZTA open data returned a malformed total", 6)
            row: dict[str, Any] = {}
            for name in by:
                if self.fields[name] not in attributes:
                    raise CLIError(f"NZTA open data left out the {name} column", 6)
                value = attributes[self.fields[name]]
                row[name] = NOT_RECORDED if value in (None, "") else value
            for i, name in enumerate(measures):
                if f"total_{i}" not in attributes:
                    raise CLIError(f"NZTA open data left out the {name} total", 6)
                value = attributes[f"total_{i}"]
                # SQL SUM over no rows is null, which is a real zero. A null for any other reason is not.
                if value is None and statistic == "sum" and not by and self.count(filters) == 0:
                    value = 0
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                    raise CLIError(f"NZTA open data returned a bad {name} total", 6)
                row[name] = round(value, 2) if name.endswith("_nzd") else int(value)
            rows.append(row)
        first = next(iter(measures))
        rows.sort(key=lambda row: -row[first])
        return rows, bool(payload.get("exceededTransferLimit"))

    def count(self, filters: dict[str, list[Any]]) -> int:
        """Matching records, asked only to prove that an empty or null reply really means none."""
        stats = [{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "matching"}]
        payload = get_json(self.url + "/query", {"where": self.where(filters), "outStatistics": json.dumps(stats),
                                                 "returnGeometry": "false"})
        try:
            [feature] = payload["features"]
            value = feature["attributes"]["matching"]
        except (KeyError, TypeError, ValueError) as exc:
            raise CLIError("NZTA open data did not say how many records match", 6) from exc
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise CLIError("NZTA open data returned a bad record count", 6)
        return value

    def distinct(self, name: str) -> list[Any]:
        if name not in self._distinct:
            rows, more = self.totals({}, [name])
            if more:
                raise CLIError(f"too many {name} values to list", 6)
            if not self.spec["measures"]:
                self._large = {**getattr(self, "_large", {}), name: {r[name] for r in rows if r["vehicles"] >= MIN_GROUP}}
            self._distinct[name] = [row[name] for row in rows if row[name] != NOT_RECORDED]
        return self._distinct[name]

    def meta(self, latest: str | None, **extra: Any) -> dict[str, Any]:
        meta: dict[str, Any] = provenance(self.url, PUBLISHER, licence=LICENCE, latest_data=latest)
        meta["dataset"] = self.spec["title"]
        if self.edited:
            meta["source_updated_at"] = self.edited
        meta.update(extra)
        return meta


def fold(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip().casefold()


def fold_place(value: Any) -> str:
    return re.sub(r" (district|city|region|territory|council)$", "", re.sub(r"( district| city)? council$", "", fold(value)))


def pick(layer: Layer, name: str, wanted: str) -> list[Any]:
    """Match a filter against the values the source holds now; anything else is an error."""
    values = layer.distinct(name)
    key = fold_place if name in ("council", "region") else fold
    if name == "type":
        if fold(wanted) == "van":
            raise CLIError("the source counts vans in both 'PASSENGER CAR/VAN' and 'GOODS VAN/TRUCK/UTILITY'; choose one", 2)
        wanted = TYPE_WORDS.get(fold(wanted)) or wanted
    if name == "class":
        wanted = CLASS_WORDS.get(fold(wanted), wanted)
    if name == "fuel":
        plug = [v for v in values if str(v).startswith("PLUG")]
        groups = {"hybrid": [v for v in values if "HYBRID" in str(v) and v not in plug], "plug-in-hybrid": plug}
        if fold(wanted) in groups:
            return groups[fold(wanted)]
    exact = [v for v in values if fold(v) == fold(wanted)] or [v for v in values if key(v) == key(wanted)]
    if len(exact) == 1:
        return exact
    near = [str(v) for v in (exact or [v for v in values if key(wanted) in key(v)] or values)]
    raise CLIError(f"{'ambiguous' if exact else 'unknown'} {name} {wanted!r}; the source has: {', '.join(sorted(near))}", 2)


def free_text(name: str, value: str) -> list[Any]:
    text = value.strip().upper()
    if not 1 <= len(text) <= 80 or not text.isprintable() or "%" in text:
        raise CLIError(f"--{name} must be 1 to 80 printable characters", 2)
    return [text]


def pick_make(layer: Layer, wanted: str) -> list[Any]:
    make = free_text("make", wanted)
    if make[0] in layer.distinct("make"):
        return make
    # Makes are typed in by hand, so only names shared by several vehicles are suggested.
    known = sorted(str(value) for value in layer._large["make"])
    near = difflib.get_close_matches(make[0], known, n=6, cutoff=0.6) or [name for name in known if make[0] in name][:6]
    raise CLIError(f"no vehicle in the register has make {make[0]!r}" + (f"; similar: {', '.join(near)}" if near else ""), 2)


def parse_by(layer: Layer, value: str | None, limit: int) -> list[str]:
    names = [part.strip() for part in value.split(",")] if value else []
    unknown = [name for name in names if name not in layer.fields]
    if unknown:
        raise CLIError(f"cannot group by {', '.join(map(repr, unknown))}; choose from {', '.join(layer.fields)}", 2)
    if len(names) > limit or len(set(names)) != len(names):
        raise CLIError(f"--by takes up to {limit} different fields", 2)
    return names


def month_number(value: Any) -> int:
    text = str(value).strip()
    names = [name.casefold() for name in MONTHS]
    if text.casefold() in names:
        return names.index(text.casefold()) + 1
    if re.fullmatch(r"\d{1,2}", text) and 1 <= int(text) <= 12:
        return int(text)
    raise CLIError(f"month must be 1 to 12 or a month name, not {value!r}", 2)


def stale_warning(year: int, month: int) -> list[str]:
    end = date(year, month, calendar.monthrange(year, month)[1])
    days = (nz_today() - end).days
    return [f"stale: the newest data is for {MONTHS[month - 1]} {year}, {days} days ago"] if days > STALE_DAYS else []


def register_period(layer: Layer) -> tuple[int, int]:
    # Two single-column queries: grouping six million rows by both columns takes the server about 50 s.
    years = [value for value in layer.distinct("registration-year") if isinstance(value, int)]
    if years:
        year = max(years)
        if year > nz_today().year:
            raise CLIError(f"the register holds a registration year in the future ({year}), so its date is unknown", 6)
        rows, _more = layer.totals({"registration-year": [year]}, ["registration-month"])
        months = [row["registration-month"] for row in rows]
        months = [month for month in months if isinstance(month, int) and 1 <= month <= 12]
        if months:
            return year, max(months)
    raise CLIError("the register states no registration month, so its date is unknown", 6)


def register_filters(layer: Layer, args: argparse.Namespace) -> dict[str, list[Any]]:
    filters: dict[str, list[Any]] = {}
    if args.make:
        filters["make"] = pick_make(layer, args.make)
    if args.model:
        filters["model"] = free_text("model", args.model)
    for name in ("fuel", "council", "type", "import-status"):
        value = getattr(args, name.replace("-", "_"))
        if value:
            filters[name] = pick(layer, name, value)
    if args.vehicle_year is not None:
        if args.vehicle_year not in layer.distinct("year"):
            raise CLIError(f"no vehicle in the register has vehicle year {args.vehicle_year}", 2)
        filters["year"] = [args.vehicle_year]
    return filters


def check_model_exists(layer: Layer, filters: dict[str, list[Any]]) -> None:
    """A zero is only an answer when the model exists; every other filter is checked before the query."""
    if "model" not in filters:
        return
    asked = {name: filters[name] for name in ("make", "model") if name in filters}
    if len(asked) == len(filters) or not layer.totals(asked, [])[0][0]["vehicles"]:
        make = f"{filters['make'][0]} " if "make" in filters else ""
        raise CLIError(f"no vehicle in the register is a {make}{filters['model'][0]}; list the exact names with "
                       f"fleet --make NAME --by model", 2)


def register_answer(layer: Layer, filters: dict[str, list[Any]], by: list[str], top: int,
                    period: tuple[int, int], warnings: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows, more, total = [], False, None
    # Model names run past the server's 2,000-group cap, so ask for those largest first.
    if by and ("model" not in by or "make" in filters):
        rows, more = layer.totals(filters, by)
        if not more:
            total = sum(row["vehicles"] for row in rows)
    if total is None:
        total = layer.totals(filters, [])[0][0]["vehicles"]
        if by and total:
            rows, more = layer.totals(filters, by, limit=top + 1)
    if not total:
        check_model_exists(layer, filters)
    extra: dict[str, Any] = {"total_vehicles": total,
                             "filters": {name: values for name, values in filters.items()}}
    if not by:
        rows = [{"vehicles": total}]
    else:
        more = more or len(rows) > top
        rows = rows[:top]
        listed = [row for row in rows if row["vehicles"] >= MIN_GROUP]
        small = len(listed) < len(rows)
        rows = listed
        in_rows = sum(row["vehicles"] for row in rows)
        if in_rows > total:
            raise CLIError("group totals exceed the overall total; the source may be mid-update", 6)
        extra.update(vehicles_in_rows=in_rows, vehicles_not_in_rows=total - in_rows,
                     truncated=bool(more and not small), small_groups_left_out=small)
        if small:
            warnings.append(f"groups of fewer than {MIN_GROUP} vehicles are left out, so no row describes a single "
                            f"vehicle; vehicles_not_in_rows counts them")
        elif more:
            warnings.append(f"only the largest {top} groups are listed; raise --top (maximum {MAX_TOP}) for more")
        if any(name.startswith("registration") for name in by):
            rows.sort(key=lambda r: tuple(str(r.get(n, "")).zfill(4) for n in ("registration-year", "registration-month")))
    year, month = period
    meta = layer.meta(f"{year}-{month:02d}", **extra)
    warnings += stale_warning(year, month)
    meta["warnings"] = warnings
    return rows, meta


def fleet(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    layer = Layer("register")
    by = parse_by(layer, args.by, 2)
    filters = register_filters(layer, args)
    warnings = ["counts vehicles on the register at the end of the latest month, whether or not their licence (rego) is current"]
    if not {"type", "make", "model", "fuel"} & {*filters, *by}:
        warnings.append("includes trailers, caravans, tractors and mobile machines; use --type or --by type to separate them")
    return register_answer(layer, filters, by, args.top, register_period(layer), warnings)


def registrations(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    layer = Layer("register")
    by = parse_by(layer, args.by, 2)
    month = month_number(args.month) if args.month else None
    year = args.year
    period = register_period(layer)
    if (year, month or 1) > period:
        raise CLIError(f"no registrations are published yet for {year}{f'-{month:02d}' if month else ''}; "
                       f"the newest month is {period[0]}-{period[1]:02d}", 2)
    filters = {**register_filters(layer, args), "registration-year": [year]}
    if month:
        filters["registration-month"] = [month]
    elif not by:
        by = ["registration-month"]
    warnings = ["counts first NZ registrations still on the register; vehicles since scrapped or exported are missing, "
                "so older years are undercounts and not past sales figures"]
    if not month and year == period[0] and period[1] < 12:
        warnings.append(f"{year} is a part year: January to {MONTHS[period[1] - 1]}")
    if "import-status" not in {*filters, *by}:
        warnings.append("mixes new vehicles, used imports and re-registrations; use --import-status new or used")
    if not {"type", "make", "model", "fuel"} & {*filters, *by}:
        warnings.append("includes trailers and machines; use --type car for cars")
    return register_answer(layer, filters, by, args.top, period, warnings)


def finish_rows(rows: list[dict[str, Any]], more: bool, top: int, warnings: list[str]) -> tuple[list[dict[str, Any]], bool]:
    if more:
        raise CLIError("too many groups for one answer; group by one field or add a filter", 2)
    more = len(rows) > top
    if more:
        warnings.append(f"only the largest {top} groups are listed; raise --top (maximum {MAX_TOP}) for more")
    return rows[:top], more


def ruc(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    layer = Layer("ruc")
    by = parse_by(layer, args.by, 2)
    periods = {(int(row["year"]), month_number(row["month"])) for row in layer.totals({}, ["year", "month"])[0]
               if NOT_RECORDED not in (row["year"], row["month"])}
    if not periods:
        raise CLIError("the RUC table states no months, so its date is unknown", 6)
    first, latest = min(periods), max(periods)
    month = month_number(args.month) if args.month else None
    if month and args.year is None:
        raise CLIError("--month needs --year", 2)
    year = args.year
    if year is None and not {"year", "month"} & set(by):
        year, month = latest
    if year is not None and not any(y == year and month in (None, m) for y, m in periods):
        raise CLIError(f"no RUC data for {year}{f'-{month:02d}' if month else ''}; the table covers "
                       f"{first[0]}-{first[1]:02d} to {latest[0]}-{latest[1]:02d}", 2)
    filters: dict[str, list[Any]] = {}
    if year is not None:
        filters["year"] = [str(year)]
    if month:
        filters["month"] = [MONTHS[month - 1]]
    for name in ("region", "council", "fuel", "type"):
        if getattr(args, name):
            filters[name] = pick(layer, name, getattr(args, name))
    warnings = ["distance is what was bought in the period, not what was driven",
                "past months change when purchases are refunded or reversed"]
    covered = sorted(p for p in periods if (year is None or p[0] == year) and (month is None or p[1] == month))
    if year is not None and month is None and len(covered) < 12:
        warnings.append(f"{year} is a part year: {len(covered)} months, {MONTHS[covered[0][1] - 1]} to {MONTHS[covered[-1][1] - 1]}")
    if "fuel" in by:
        warnings.append("RUC trailers have no fuel and appear as 'not recorded'")
    total = layer.totals(filters, [])[0][0]
    rows, more = [total], False
    if by:
        rows, more = finish_rows(*layer.totals(filters, by), args.top, warnings)
        if {"year", "month"} & set(by):
            rows.sort(key=lambda r: (str(r.get("year", "")), MONTHS.index(r["month"]) if r.get("month") in MONTHS else 0))
    warnings += stale_warning(*latest)
    span = f"{covered[0][0]}-{covered[0][1]:02d}/{covered[-1][0]}-{covered[-1][1]:02d}"
    return rows, layer.meta(f"{latest[0]}-{latest[1]:02d}", period=span, filters=filters, total=total,
                            truncated=more, warnings=warnings)


def pick_year(layer: Layer, wanted: str | None) -> tuple[str, str]:
    years = sorted(str(value) for value in layer.distinct("year"))
    if not years:
        raise CLIError("the table states no years, so its date is unknown", 6)
    if wanted is None:
        return years[-1], years[-1]
    text = re.sub(r"^20(\d\d)/", r"\1/", wanted.strip())
    if text not in years:
        raise CLIError(f"unknown year {wanted!r}; the source has: {', '.join(years)}", 2)
    return text, years[-1]


def licences(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    layer = Layer("licences")
    by = parse_by(layer, args.by, 2)
    year, latest = pick_year(layer, args.year)
    filters: dict[str, list[Any]] = {} if "year" in by and args.year is None else {"year": [year]}
    warnings = ["the source's year runs 1 July to 30 June, counted on the following 1 July; "
                "Gisborne, Tasman, West Coast and Chatham Islands are inside 'Misc'"]
    if args.licence_class:
        filters["class"] = pick(layer, "class", args.licence_class)
    elif "class" not in by:
        filters["class"] = [pick(layer, "class", "car")[0]]
        warnings.append("car licences (class 1) only; use --class motorcycle or --by class for the rest")
    if "class" in by:
        warnings.append("people with both a car and a motorcycle licence are in both classes, so do not add the classes together")
    for name in ("region", "stage", "age"):
        if getattr(args, name):
            filters[name] = pick(layer, name, getattr(args, name))
    rows, more = finish_rows(*layer.totals(filters, by), args.top, warnings) if by else layer.totals(filters, [])
    if "year" in by:
        rows.sort(key=lambda row: str(row["year"]))
    return rows, layer.meta(latest, period=year if "year" in filters else "all years", filters=filters,
                            truncated=more, warnings=warnings)


def pass_rates(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    layer = Layer("pass-rates")
    by = parse_by(layer, args.by, 2)
    year, latest = pick_year(layer, args.year)
    filters: dict[str, list[Any]] = {} if "year" in by and args.year is None else {"year": [year]}
    for name in ("region", "test", "age"):
        if getattr(args, name):
            filters[name] = pick(layer, name, getattr(args, name))
    warnings = ["counts tests, not people; terminated tests count as fails; region is where the test was sat"]
    if "test" not in {*filters, *by}:
        if len(by) == 2:
            warnings.append("mixes learner, restricted and full tests; use --test to separate them")
        else:
            by = [*by, "test"]
    rows, more = finish_rows(*layer.totals(filters, by), args.top, warnings) if by else layer.totals(filters, [])
    for row in rows:
        if row["passes"] + row["fails"] != row["tests"]:
            warnings.append("passes and fails do not add up to tests in at least one row")
        # Recomputed from counts: averaging the source's own rates would be wrong.
        row["pass_rate"] = round(row["passes"] / row["tests"], 4) if row["tests"] else None
    if "year" in by:
        rows.sort(key=lambda row: str(row["year"]))
    return rows, layer.meta(latest, period=year if "year" in filters else "all years", filters=filters,
                            truncated=more, warnings=list(dict.fromkeys(warnings)))


def sources(_args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = []
    for key in DATASETS:
        layer = Layer(key)
        if key == "register":
            latest = "{}-{:02d}".format(*register_period(layer))
        elif key == "ruc":
            latest = "{}-{:02d}".format(*max((int(r["year"]), month_number(r["month"]))
                                             for r in layer.totals({}, ["year", "month"])[0]))
        else:
            latest = pick_year(layer, None)[1]
        rows.append({"dataset": key, **layer.meta(latest), "title": DATASETS[key]["title"],
                     "group_by": list(layer.fields),
                     "item_page": f"https://www.arcgis.com/home/item.html?id={DATASETS[key]['item']}"})
        rows[-1]["dataset"] = key
    return rows, provenance(CATALOGUE_URL, PUBLISHER, licence=LICENCE)


COMMANDS = {"fleet": fleet, "registrations": registrations, "ruc": ruc, "licences": licences,
            "pass-rates": pass_rates, "sources": sources}


def year_arg(value: str) -> int:
    if not re.fullmatch(r"(18|19|20)\d\d", value):
        raise argparse.ArgumentTypeError("year must be four digits, such as 2026")
    return int(value)


def top_arg(value: str) -> int:
    if not re.fullmatch(r"\d{1,4}", value) or not 1 <= int(value) <= MAX_TOP:
        raise argparse.ArgumentTypeError(f"--top must be 1 to {MAX_TOP}")
    return int(value)


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str, dataset: str | None) -> argparse.ArgumentParser:
        command = sub.add_parser(name, help=help_text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        if dataset:
            command.add_argument("--by", metavar="FIELD[,FIELD]",
                                 help="group totals by: " + ", ".join(DATASETS[dataset]["fields"]))
            command.add_argument("--top", type=top_arg, default=DEFAULT_TOP, help=f"largest groups to list (default {DEFAULT_TOP})")
        return command

    for name, help_text in (("fleet", "count vehicles on the register now"),
                            ("registrations", "count first NZ registrations in a year or month")):
        command = add(name, help_text, "register")
        command.add_argument("--make", help="exact make, such as Toyota")
        command.add_argument("--model", help="exact model, such as Leaf")
        command.add_argument("--fuel", help="source fuel code, or the group hybrid or plug-in-hybrid")
        command.add_argument("--council", help="city or district council area of the owner")
        command.add_argument("--type", help="vehicle type: car, ute, motorcycle, trailer, bus or a source value")
        command.add_argument("--import-status", help="new, used, re-reg or scratch")
        command.add_argument("--vehicle-year", type=year_arg, help="the vehicle's model year")
        if name == "registrations":
            command.add_argument("--year", type=year_arg, required=True, help="year of first NZ registration")
            command.add_argument("--month", help="1 to 12 or a month name")
    command = add("ruc", "road user charges bought: distance, licences and dollars", "ruc")
    command.add_argument("--year", type=year_arg, help="calendar year (default: the latest month)")
    command.add_argument("--month", help="1 to 12 or a month name; needs --year")
    command.add_argument("--region", help="owner's region")
    command.add_argument("--council", help="owner's city or district council area")
    command.add_argument("--fuel", help="source fuel code, or the group hybrid or plug-in-hybrid")
    command.add_argument("--type", help="vehicle type: car, ute, truck, bus or a source value")
    command = add("licences", "driver licence holders", "licences")
    command.add_argument("--year", help="July to June year such as 2025/26 (default latest)")
    command.add_argument("--region", help="licence holder's region")
    command.add_argument("--class", dest="licence_class", help="car (default) or motorcycle")
    command.add_argument("--stage", help="learner, restricted or full")
    command.add_argument("--age", help="source age group, such as 25-29")
    command = add("pass-rates", "driver licence tests sat and passed", "pass-rates")
    command.add_argument("--year", help="calendar year (default latest)")
    command.add_argument("--region", help="region where the test was sat")
    command.add_argument("--test", help="learner, restricted or full")
    command.add_argument("--age", help="source age group, such as '16-24 years'")
    add("sources", "datasets, licences and the newest data in each", None)
    return parser


def human(rows: list[dict[str, Any]], meta: dict[str, Any]) -> None:
    for row in rows:
        if "group_by" in row:
            print(f"{row['dataset']}: {row['title']}, latest {row['latest_data']}, {row['licence']}, {row['item_page']}")
            continue
        print("  ".join(f"{key}={value:,}" if isinstance(value, int) and "year" not in key and "month" not in key
                        else f"{key}={value}" for key, value in row.items()))
    if not rows:
        print("No groups to list.")
    if "vehicles_not_in_rows" in meta:
        print(f"Total {meta['total_vehicles']:,}; {meta['vehicles_not_in_rows']:,} not in the rows above")
    for key in ("period", "latest_data"):
        if key in meta:
            print(f"{key.replace('_', ' ').capitalize()}: {meta[key]}")
    for warning in meta.get("warnings", []):
        print(f"Note: {warning}")
    print(f"Source: {meta['source_url']} ({PUBLISHER}, {LICENCE}), retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        rows, meta = COMMANDS[args.command](args)
    except CLIError as exc:
        if "--json" in argv:
            meta = provenance(CATALOGUE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-vehicle-register: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
    else:
        human(rows, meta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
