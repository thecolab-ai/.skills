#!/usr/bin/env python3
"""Read one Awanui collection centre directory and its public notices."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOME = "https://www.awanuilabs.co.nz/"
API = "https://loc.aphg.co.nz/wp-json/labtests/v1/collection-centres/?website="
OWNER = "Awanui Labs"
LICENCE = "© Awanui. Non-commercial attribution terms reference a different hostname. Check reuse rights."
NOTICE = ("Directory only. Hours undated, Pacific/Auckland time assumed. Separate holiday schedules, "
          "temporary changes and restrictions may apply. Check regional notices. Live opening unknown.")
DIRECTORIES = {
    "auckland": ("north/auckland", "labtests"),
    "northland": ("north/northland", "norpath"),
    "taranaki": ("central/taranaki", "taranaki-pathology"),
    "hawkes-bay": ("central/hawkesbay", "hawkes-bay-scl"),
    "wellington": ("central/wellington", "wellington-scl"),
    "canterbury": ("south/canterbury", "canterbury-scl"),
    "nelson-marlborough-tasman": ("south/nmt", "medlab-south"),
    "otago-southland": ("south/otagosouthland", "southern-community-laboratories"),
}


def request_key(url):
    parts = urlsplit(url)
    params = sorted(parse_qsl(parts.query, keep_blank_values=True))
    return parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"), params


def fetch_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource")
    return body


def fetch_text(url, **options):
    body = fetch_bytes(url, expect_json=False, **options)
    return body.decode("utf-8")


def fetch_json(url, **options):
    body = fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    reply = json.loads(body.decode("utf-8"))
    if isinstance(reply, dict) and isinstance(reply.get("data"), dict):
        status = reply["data"].get("status")
        if status in (401, 403, 429):
            raise nzfetch.Blocked(f"WordPress denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"WordPress unavailable ({status})")
    return reply


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    if not isinstance(value, str) or "�" in value:
        raise ValueError("Unreadable text")
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    return " ".join(html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", value)).split())


def notices(page, root, site):
    if ('</html>' not in page or '"lab_database_url":"https://loc.aphg.co.nz"' not in page
            or f'"centre_url":"{root}collection-centre/"' not in page
            or re.findall(r'var api = \{"website":"([^"]+)"', page) != [site]):
        raise ValueError("Unexpected regional directory")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not modified.tzinfo or modified > datetime.now(timezone.utc):
        raise ValueError("Unverified page date")
    section, = re.findall(r'<div class="entry-content col-md-8">(.*?)</div><!-- .entry-content -->', page, re.S)
    section = re.sub(r"<!--.*?-->", "", section, flags=re.S)
    links = re.findall(r'href="(https://www\.awanuilabs\.co\.nz/[a-zA-Z0-9/-]+)"', section)
    message = clean(re.sub(r"</(?:li|p|h[1-6])>|<br\s*/?>", " ", section))
    if not message or "<script" in section:
        raise ValueError("Regional notice unavailable")
    return stamp, message, links


def directory_name(value):
    return plain(value).replace(" ", "-")


def profile(item, title, root, issues):
    slug = item["slug"]
    name = clean(item["name"])
    if not name or not re.fullmatch(r"[a-z0-9-]+", slug):
        raise ValueError("Missing name or slug")
    parts = [clean(item[k]) for k in ("address", "street", "region", "city", "post_code")]
    source_address = ", ".join(part for part in parts if part)
    parts = [part.strip(", ") for part in parts]
    if parts[2] == parts[3]:
        parts[2] = ""
    if not any(parts[:2]) or not parts[3] or not parts[4]:
        issues.append(f"{name}: incomplete address")
    hours = item.get("opening_hours")
    if not isinstance(hours, list) or not hours or not all(isinstance(s, str) and clean(s) for s in hours):
        issues.append(f"{name}: hours unknown")
        hours = None
    else:
        hours = [clean(s) for s in hours]
    details = {}
    for key in ("phone_number", "services", "payment_facilities", "test_type", "accessibility", "location_type"):
        value = item.get(key)
        try:
            if key in ("test_type", "accessibility", "location_type"):
                if value and not isinstance(value, list):
                    raise ValueError("Invalid list")
                details[key] = [clean(entry) for entry in value] if value else None
            else:
                text = clean(value) if value else ""
                if key == "phone_number":
                    text = text.removeprefix("Book a lab test online here").strip()
                details[key] = text or None
        except ValueError:
            issues.append(f"{name}: unreadable {key}")
            details[key] = None
    return dict(area=title, name=name, address=", ".join(part for part in parts if part),
                source_address=source_address, **details,
                opening_hours=hours, extra_info=clean(item["extra_info"]) or None,
                url=f"{root}collection-centre/{slug}/")


def centres(data, root):
    mapped = data["map_data"]
    if not isinstance(mapped, list) or not mapped or len(data) < 2:
        raise ValueError("Missing centre map")
    # Reconcile both views by ID. Ambiguous IDs cannot verify either copy.
    index = defaultdict(list)
    groups = defaultdict(list)
    rows, skipped, issues = [], [], []

    def centre_id(item):
        key = item.get("id") if isinstance(item, dict) else None
        return key if type(key) is int and key > 0 else None

    for item in mapped:
        index[centre_id(item)].append(item)
    for key, group in data.items():
        if key == "map_data":
            continue
        title = clean(group["title"])
        if not title or key != group["slug"] or not isinstance(group["data"], list):
            raise ValueError("Unrecognised directory grouping")
        if not group["data"]:
            issues.append(f"Unverified empty centre group: {title}")
        for item in group["data"]:
            groups[centre_id(item)].append((title, item))
    for key, entries in groups.items():
        copies = index.pop(key, [])
        for position, (title, item) in enumerate(entries, 1):
            try:
                if key is None or len(entries) != 1 or copies != [item]:
                    raise ValueError("missing, duplicate or inconsistent centre")
                rows.append(profile(item, title, root, issues))
            except (TypeError, KeyError, ValueError):
                name = item.get("name") if isinstance(item, dict) else None
                label = name if isinstance(name, str) and name.strip() else f"record {position}"
                skipped.append(f"{title} / {label} (centre ID {key or 'unknown'})")
    for key, copies in index.items():
        for item in copies:
            name = item.get("name") if isinstance(item, dict) else None
            skipped.append(f"Map only: {name or 'unknown'} (centre ID {key or 'unknown'})")
    if not rows:
        raise ValueError("Missing centres or incomplete listing")
    return rows, skipped, issues


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", type=directory_name, choices=DIRECTORIES)
    parser.add_argument("--search", help="part of centre name, area or address")
    parser.add_argument("--json", action="store_true")
    url = HOME
    try:
        args = parser.parse_args(argv)
        term = plain((args.search or "").strip())
        if args.search is not None and not term:
            raise Invalid("Enter a non-empty search")
        path, site = DIRECTORIES[args.directory]
        root = HOME + path + "/"
        url = root + ("for-patients/" if args.directory == "canterbury" else "") + "collection-centres/"
        page = fetch_text(url, allowed_hosts=["www.awanuilabs.co.nz"], timeout=15, max_bytes=600000)
        stamp, news, links = notices(page, root, site)
        data = fetch_json(API + site, allowed_hosts=["loc.aphg.co.nz"], timeout=15, max_bytes=1500000)
        rows, skipped, issues = centres(data, root)
        # Also accept addresses copied before repeated commas and city names were removed.
        matches = []
        for row in rows:
            fields = (row["area"], row["name"], row["address"], row.pop("source_address"))
            if any(term in plain(field) for field in fields):
                matches.append(row)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(directory=args.directory, data_url=API + site, latest_data_kind="regional page modified",
                    regional_text=news, regional_links=links, notice=NOTICE, total=len(rows) + len(skipped),
                    returned=len(matches), paging_complete=True, partial=bool(skipped or issues), issues=issues,
                    skipped_count=len(skipped), skipped=skipped)
        if not matches:
            if meta["partial"]:
                return error_envelope(6, "No verified match in incomplete directory", meta)
            return error_envelope(2, "No matching centre in this directory", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Awanui directory ({exc})", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        if meta.get("partial"):
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], *meta["issues"], file=sys.stderr)
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, meta["directory"], meta["returned"], "of", meta["total"], "centres. Single response.")
        print(meta["notice"])
        print("Regional page modified", meta["latest_data"], "|", meta["regional_text"], *meta["regional_links"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], *meta["issues"])
        for r in data["results"]:
            print(r["area"], r["name"], r["address"], r["url"], sep=" | ")
            print("  ", " | ".join(r["opening_hours"] or ["Hours unknown"]), r["extra_info"] or "")
            for key in ("phone_number", "services", "test_type", "accessibility", "location_type", "payment_facilities"):
                value = r[key]
                if value:
                    print("  ", key.replace("_", " ").capitalize(), " | ".join(value) if isinstance(value, list) else value)
        print(meta["source_url"], meta["data_url"], "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
