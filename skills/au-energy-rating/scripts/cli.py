#!/usr/bin/env python3
"""Read the Australian Energy Rating CKAN package and bounded datastore previews.

The CLI calls only data.gov.au CKAN action endpoints. It does not download the
multi-megabyte CSV resources and it does not accept a caller-supplied URL.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import sys
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlencode, urlparse

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

MODEL_FIELDS = ("Model_No", "Model No", "Model", "Model Number", "Model no")
ALLOWED_HOST = "data.gov.au"
PACKAGE_ID = "559708e5-480e-4f94-8429-c49571e82761"
API_ROOT = "https://data.gov.au/data/api/3/action/"
PACKAGE_URL = API_ROOT + "package_show?" + urlencode({"id": PACKAGE_ID})
PUBLISHER = (
    "Australian Government Department of Climate Change, Energy, "
    "the Environment and Water"
)
USER_AGENT = (
    "thecolab-au-energy-rating/1.0 "
    "(public CKAN read; +https://github.com/thecolab-ai/.skills)"
)
TIMEOUT_SECONDS = 15
MAX_LIMIT = 20
MAX_BYTES = 524288
UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
Fetch = Callable[[str], dict[str, Any]]


class SkillError(Exception):
    def __init__(self, message: str, code: int, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class InputError(ValueError):
    """Argparse failure emitted as a typed error, before any network call."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def assert_allowed_url(url: str, *, redirect: bool = False) -> None:
    """Reject any request or redirect that leaves official HTTPS on data.gov.au."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    kind = "redirect host" if redirect else "request URL"
    if (
        parsed.scheme != "https"
        or host != ALLOWED_HOST
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise SkillError(
            f"{kind} is outside the data.gov.au https allowlist: {host or 'unknown'}",
            7,
        )
    try:
        port = parsed.port
    except ValueError as exc:
        raise SkillError(
            f"{kind} is outside the data.gov.au https allowlist: invalid port",
            7,
        ) from exc
    if port not in (None, 443):
        raise SkillError(
            f"{kind} is outside the data.gov.au https allowlist: non-default port",
            7,
        )


def clean_name(value: str) -> str:
    """Collapse CKAN's space-padded resource titles without dropping tokens."""
    return re.sub(r"[ \t]+", " ", value).strip()


def clean_notes(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def preview_url(resource_id: str, limit: int, filters: dict | None = None) -> str:
    params = {"resource_id": resource_id, "limit": str(limit)}
    if filters:
        params["filters"] = json.dumps(filters)
    return API_ROOT + "datastore_search?" + urlencode(params)


def model_type(value: str) -> str:
    if not value.strip() or len(value) > 250 or not value.isprintable():
        raise argparse.ArgumentTypeError("--model needs a nonblank model number up to 250 characters")
    return value


def resource_id_type(value: str) -> str:
    if "://" in value or "/" in value or value.lower().startswith("http"):
        raise argparse.ArgumentTypeError(
            "resource must be a datastore id from package, not a URL"
        )
    if not UUID_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(
            "resource must be a lowercase UUID from package"
        )
    return value


def limit_type(value: str) -> int:
    if not re.fullmatch(r"[0-9]+", value):
        raise argparse.ArgumentTypeError(
            f"--limit must be an integer from 1 to {MAX_LIMIT}"
        )
    limit = int(value)
    if limit < 1 or limit > MAX_LIMIT:
        raise argparse.ArgumentTypeError(
            f"--limit must be an integer from 1 to {MAX_LIMIT}"
        )
    return limit


def decode_response(status: int, headers: Mapping[str, str], body: bytes) -> dict[str, Any]:
    """Turn one bounded HTTP response into a CKAN object, or a typed error.

    Error statuses are decided before the body is parsed, so a 429 or 503 body
    cannot be treated as a successful row set.
    """
    if status == 429:
        retry_after = headers.get("Retry-After") if headers is not None else None
        if not isinstance(retry_after, str) or not retry_after.strip() or len(retry_after) > 200:
            retry_after = None
        else:
            retry_after = retry_after.strip()
        raise SkillError("network error: HTTP 429", 4, retry_after=retry_after)
    if status in {401, 403, 406, 451}:
        raise SkillError(f"network error: HTTP {status}", 4)
    if status != 200:
        raise SkillError(f"network error: HTTP {status}", 5)
    if len(body) > MAX_BYTES:
        raise SkillError(
            "source schema failure: response exceeded the byte cap and was not parsed",
            6,
        )
    def _reject_constant(constant: str) -> None:
        raise SkillError(f"source schema failure: non-standard JSON constant {constant}", 6)

    try:
        payload = json.loads(body.decode("utf-8"), parse_constant=_reject_constant)
    except SkillError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SkillError("source schema failure: non-JSON or truncated JSON", 6) from exc
    if not isinstance(payload, dict):
        raise SkillError("source schema failure: expected a JSON object", 6)
    return payload


def fetch_json(url: str) -> dict[str, Any]:
    assert_allowed_url(url)
    try:
        body, _, final_url = nzfetch.fetch_bytes(
            url, allowed_hosts=[ALLOWED_HOST], timeout=TIMEOUT_SECONDS,
            accept="application/json", headers={"User-Agent": USER_AGENT}, max_bytes=MAX_BYTES,
        )
    except nzfetch.FetchError as exc:
        if exc.refused_redirect or "redirect downgrade" in str(exc):
            raise SkillError("redirect outside the HTTPS allowlist", 7) from exc
        if isinstance(exc, nzfetch.Blocked) or exc.status in {401, 403, 406, 429, 451}:
            raise SkillError(f"source blocked: {exc}", 4, exc.retry_after) from exc
        if isinstance(exc, (nzfetch.ResponseTooLarge, nzfetch.InvalidCompressedBody)):
            raise SkillError(f"invalid source body: {exc}", 6) from exc
        raise SkillError(f"network error: {exc}", 5) from exc
    assert_allowed_url(final_url, redirect=True)
    return decode_response(200, {}, body)


def require_result(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("success") is not True:
        raise SkillError(
            "source schema failure: CKAN success was not true; no rows were invented",
            6,
        )
    result = payload.get("result")
    if not isinstance(result, dict):
        raise SkillError("source schema failure: CKAN result was not an object", 6)
    return result


def _required_text(result: Mapping[str, Any], key: str) -> str:
    value = result.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SkillError(f"source schema failure: package {key} was missing", 6)
    return value


def parse_package(payload: dict[str, Any]) -> dict[str, Any]:
    result = require_result(payload)
    package_id = _required_text(result, "id")
    if package_id != PACKAGE_ID:
        raise SkillError(
            "source schema failure: response was not the energy-rating package",
            6,
        )
    organisation = result.get("organization")
    if not isinstance(organisation, dict):
        raise SkillError("source schema failure: package organisation was missing", 6)
    publisher = organisation.get("title")
    if not isinstance(publisher, str) or not publisher.strip():
        raise SkillError("source schema failure: package organisation title was missing", 6)
    notes = result.get("notes")
    if notes is None:
        notes_text = ""
    elif isinstance(notes, str):
        notes_text = clean_notes(notes)
    else:
        raise SkillError("source schema failure: package notes were not text", 6)
    licence_title = result.get("license_title")
    licence_id = result.get("license_id")
    licence_url = result.get("license_url")
    if licence_title is not None and not isinstance(licence_title, str):
        raise SkillError("source schema failure: licence title was not text", 6)
    if licence_id is not None and not isinstance(licence_id, str):
        raise SkillError("source schema failure: licence id was not text", 6)
    if licence_url is not None and not isinstance(licence_url, str):
        raise SkillError("source schema failure: licence URL was not text", 6)
    modified = result.get("metadata_modified")
    if modified is not None and not isinstance(modified, str):
        raise SkillError("source schema failure: metadata_modified was not text", 6)
    raw_resources = result.get("resources")
    if not isinstance(raw_resources, list):
        raise SkillError("source schema failure: package resources were not a list", 6)
    count = result.get("num_resources", len(raw_resources))
    if type(count) is not int or count < len(raw_resources):
        raise SkillError("invalid or inconsistent catalogue resource count", 6)
    resources: list[dict[str, Any]] = []
    duplicates = repeated_ids(raw_resources, "id")
    skipped = []
    for pos, item in enumerate(raw_resources, 1):
        try:
            resources.append(_parse_resource(item, duplicates))
        except SkillError as exc:
            skipped.append({"position": pos, "id": item.get("id") if isinstance(item, dict) else None,
                            "reason": str(exc)})
    if not resources:
        raise SkillError("package contained no usable resources", 6)
    return {
        "skipped": skipped,
        "resource_count": count,
        "missing_count": count - len(raw_resources),
        "package_id": package_id,
        "name": _required_text(result, "name"),
        "title": _required_text(result, "title"),
        "organisation": publisher.strip(),
        "licence_id": licence_id,
        "licence_title": licence_title.strip() if isinstance(licence_title, str) and licence_title.strip() else None,
        "licence_url": licence_url,
        "metadata_modified": modified,
        "notes": notes_text,
        "resources": resources,
    }


def _parse_resource(item: Any, duplicates: set) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise SkillError("source schema failure: a package resource was not an object", 6)
    resource_id = item.get("id")
    if not isinstance(resource_id, str) or not UUID_RE.fullmatch(resource_id):
        raise SkillError("source schema failure: a resource id was not a lowercase UUID", 6)
    if resource_id in duplicates:
        raise SkillError("source schema failure: duplicate resource id", 6)
    name = item.get("name")
    if not isinstance(name, str) or not clean_name(name):
        raise SkillError("source schema failure: a resource name was empty", 6)
    active = item.get("datastore_active")
    if not isinstance(active, bool):
        raise SkillError("source schema failure: datastore_active was not a boolean", 6)
    fmt = item.get("format")
    if fmt is not None and not isinstance(fmt, str):
        raise SkillError("source schema failure: resource format was not text", 6)
    size = item.get("size")
    if size is not None and (type(size) is not int or size < 0):
        raise SkillError("source schema failure: resource size was not a positive integer or null", 6)
    modified = item.get("last_modified")
    if modified is not None and not isinstance(modified, str):
        raise SkillError("source schema failure: resource last_modified was not text", 6)
    return {
        "id": resource_id,
        "name": clean_name(name),
        "format": fmt,
        "datastore_active": active,
        "size": size,
        "last_modified": modified,
    }


def repeated_ids(rows: list, key: str) -> set:
    counts = Counter(row[key] for row in rows
                     if isinstance(row, dict) and type(row.get(key)) in (int, str))
    return {key for key, count in counts.items() if count > 1}


def datastore(payload: dict, resource_id: str, limit: int, filters: dict | None) -> tuple[dict, set, str]:
    result = require_result(payload)
    if (result.get("resource_id") != resource_id or type(result.get("limit")) is not int
            or result["limit"] != limit or result.get("filters", {}) != (filters or {})
            or result.get("offset", 0) != 0):
        raise SkillError("datastore resource, filter or page did not match request", 6)
    fields = result.get("fields")
    if not isinstance(fields, list):
        raise SkillError("missing datastore fields", 6)
    keys = {f["id"] for f in fields if isinstance(f, dict) and isinstance(f.get("id"), str)}
    models = keys.intersection(MODEL_FIELDS)
    if len(keys) != len(fields) or "_id" not in keys or len(models) != 1:
        raise SkillError("missing or ambiguous model column or changed datastore fields", 6)
    total, rows = result.get("total"), result.get("records")
    if (type(total) is not int or total < 0 or result.get("total_was_estimated") is not False
            or not isinstance(rows, list) or len(rows) > min(total, limit)):
        raise SkillError("inconsistent datastore count, estimate or page length", 6)
    if total == 0:
        raise SkillError("no matching rows in this datastore", 2)
    return result, keys, models.pop()


def parse_preview(payload: dict, resource_id: str, limit: int, filters: dict | None = None):
    result, keys, model = datastore(payload, resource_id, limit, filters)
    rows = result["records"]
    duplicates = repeated_ids(rows, "_id")
    parsed, skipped = [], []
    for pos, row in enumerate(rows, 1):
        rid = row.get("_id") if isinstance(row, dict) else None
        if type(rid) is not int or rid <= 0 or rid in duplicates:
            reason = "invalid or repeated row id"
        elif (set(row) != keys or any(isinstance(v, (list, dict)) or
                                     isinstance(v, str) and "�" in v for v in row.values())):
            reason = "missing, damaged or unexpected fields"
        elif not isinstance(row[model], str) or not row[model].strip() or (filters and filters.get(model) != row[model]):
            reason = "missing or mismatched model"
        else:
            parsed.append(row)
            continue
        skipped.append({"position": pos, "id": rid, "reason": reason})
    if not parsed:
        raise SkillError("datastore reported results but returned no usable matching rows", 6)
    total = result["total"]
    return parsed, {
        "total": total, "limit": limit, "model_field": model, "filters": filters or {},
        "skipped_count": len(skipped), "skipped": skipped,
        "missing_count": min(limit, total) - len(rows),
        "paging_complete": len(rows) == total,
    }


def coverage(meta: dict, package: dict) -> None:
    try:
        modified = datetime.fromisoformat(meta.get("latest_data") or "").date()
        age = (datetime.now(timezone.utc).date() - modified).days
        freshness = "stale" if age > 45 else "unknown" if age < 0 else "recent"
    except ValueError:
        freshness = "unknown"
    meta.update(freshness=freshness, package_skipped=package["skipped"],
                package_skipped_count=len(package["skipped"]), package_missing_count=package["missing_count"])
    meta["partial"] = bool(freshness != "recent" or package["skipped"] or meta.get("skipped")
                           or package["missing_count"] or meta.get("missing_count") or not meta["paging_complete"])


def print_source(meta: dict) -> None:
    print(f"{meta['publisher']} | {meta.get('licence', 'licence unknown')} | {meta['source_url']}")
    print(f"Modified {meta.get('latest_data', 'unknown')} (source time) | {meta['freshness']} | "
          f"retrieved {meta['retrieved_at']} | partial={meta['partial']} | paging_complete={meta['paging_complete']}")
    if meta["package_missing_count"]:
        print(f"Missing from catalogue: {meta['package_missing_count']}")
    if meta.get("missing_count"):
        print(f"Missing from requested page: {meta['missing_count']}")
    for key in ("package_skipped", "skipped"):
        if meta.get(key):
            print(f"{key} ({len(meta[key])}): {meta[key]}")


def source_meta(
    source_url: str,
    *,
    publisher: str = PUBLISHER,
    licence: str | None = None,
    latest_data: str | None = None,
) -> dict[str, Any]:
    return provenance(
        source_url,
        publisher,
        licence=licence,
        latest_data=latest_data,
    )


def emit_json(payload: dict[str, Any]) -> None:
    try:
        text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)
    except ValueError as exc:
        raise SkillError("source schema failure: result was not finite JSON", 6) from exc
    print(text)


def emit_error(exc: SkillError, as_json: bool, meta: dict[str, Any]) -> int:
    if as_json:
        emit_json(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after))
    else:
        print(f"au-energy-rating: {exc}", file=sys.stderr)
    return exc.code


def load_package(fetch: Fetch) -> dict[str, Any]:
    return parse_package(fetch(PACKAGE_URL))


def select_resource(package: dict[str, Any], resource_id: str) -> dict[str, Any]:
    matches = [item for item in package["resources"] if item["id"] == resource_id]
    if not matches and (package["skipped"] or package["missing_count"]):
        raise SkillError("cannot confirm membership in incomplete resource list", 6)
    if not matches:
        raise SkillError(
            "resource is not in the energy-rating package; run package to list ids",
            2,
        )
    resource = matches[0]
    if resource["datastore_active"] is not True:
        raise SkillError(
            "resource is not datastore-active; CSV and dictionary downloads are not supported",
            2,
        )
    return resource


def command_package(as_json: bool, fetch: Fetch) -> int:
    package = load_package(fetch)
    meta = source_meta(
        PACKAGE_URL,
        publisher=package["organisation"],
        licence=package["licence_title"],
        latest_data=package["metadata_modified"],
    )
    meta.update(total=package["resource_count"], paging_complete=not package["missing_count"])
    coverage(meta, package)
    payload = result_envelope([package], meta)
    if as_json:
        emit_json(payload)
        return 0
    print_source(meta)
    print(package["title"])
    print(f"name: {package['name']}")
    print(f"organisation: {package['organisation']}")
    licence = package["licence_title"] or "not stated"
    if package["licence_id"]:
        licence = f"{licence} ({package['licence_id']})"
    print(f"licence: {licence}")
    if package["licence_url"]:
        print(f"licence url: {package['licence_url']}")
    print(f"metadata modified: {package['metadata_modified'] or '-'}")
    if package["notes"]:
        print(package["notes"])
    print(f"resources: {len(package['resources'])}")
    for resource in package["resources"]:
        mode = "datastore" if resource["datastore_active"] else "not previewable"
        print(
            f"- {resource['name']} [{resource['format'] or '-'}] {mode} id={resource['id']}"
        )
    return 0


def command_preview(resource_id: str, limit: int, as_json: bool, fetch: Fetch, model: str | None) -> int:
    package = load_package(fetch)
    resource = select_resource(package, resource_id)
    filters = None
    if model is not None:
        schema = fetch(preview_url(resource_id, 0))
        _, _, column = datastore(schema, resource_id, 0, None)
        filters = {column: model}
    url = preview_url(resource_id, limit, filters)
    records, page = parse_preview(fetch(url), resource_id, limit, filters)
    meta = source_meta(
        url,
        publisher=package["organisation"],
        licence=package["licence_title"],
        latest_data=resource["last_modified"],
    )
    meta["resource_id"] = resource["id"]
    meta["resource_name"] = resource["name"]
    meta.update(page)
    coverage(meta, package)
    if package["licence_url"]:
        meta["licence_url"] = package["licence_url"]
    payload = result_envelope(records, meta)
    if as_json:
        emit_json(payload)
        return 0
    print(f"{resource['name']} ({resource['id']})")
    print_source(meta)
    print(f"showing {len(records)} of {meta['total']}")
    for record in records:
        bits = []
        for key in ("Brand", "Brand Name", "Brand_Reg", page["model_field"], "c_star_mixed",
                    "Star Rating", "Star2009", "Star2", "New Star"):
            if key in record:
                bits.append(f"{key}={record[key]!s}")
        print("- " + " | ".join(bits))
    return 0


def main(argv: list[str] | None = None, fetch: Fetch | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = ArgumentParser(description="Read the Australian Energy Rating CKAN package")
    sub = parser.add_subparsers(dest="command", required=True)
    package = sub.add_parser("package", help="show the energy-rating package, resources and licence")
    package.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    preview = sub.add_parser(
        "preview",
        help="preview one datastore-active resource without downloading its CSV",
    )
    preview.add_argument("resource_id", type=resource_id_type, help="lowercase resource UUID from package")
    preview.add_argument("--limit", type=limit_type, default=5, help=f"rows to return, from 1 to {MAX_LIMIT}")
    preview.add_argument("--model", type=model_type, help="exact model number in this table")
    preview.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    try:
        args = parser.parse_args(argv)
    except InputError as exc:
        meta = source_meta(PACKAGE_URL)
        if "--json" in argv:
            emit_json(error_envelope(2, str(exc), meta))
        else:
            parser.print_usage(sys.stderr)
            print(f"au-energy-rating: {exc}", file=sys.stderr)
        return 2

    last_url = PACKAGE_URL

    def fetcher(url: str) -> dict:
        nonlocal last_url
        last_url = url
        return (fetch or fetch_json)(url)

    as_json = bool(args.json)
    try:
        if args.command == "package":
            return command_package(as_json, fetcher)
        return command_preview(args.resource_id, args.limit, as_json, fetcher, args.model)
    except SkillError as exc:
        return emit_error(exc, as_json, source_meta(last_url))


if __name__ == "__main__":
    raise SystemExit(main())
