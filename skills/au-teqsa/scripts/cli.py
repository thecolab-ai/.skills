#!/usr/bin/env python3
"""Read the Overview and Registration fields on one TEQSA provider page."""
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.teqsa.gov.au"
OWNER = "Tertiary Education Quality and Standards Agency"
LICENCE = "CC BY 3.0 Australia with exceptions"
WARNING = ("Page update date unknown. Keep registration wording and dates together. "
           "Courses, regulatory decisions and conditions are outside this lookup.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


class CanonicalLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "link" and any(k == "rel" and "canonical" in (v or "").lower().split()
                                 for k, v in attrs):
            hrefs = [v for k, v in attrs if k == "href"]
            self.urls.append(hrefs[0] if len(hrefs) == 1 else None)


def tab(page, name):
    parts = re.findall(rf'<details [^>]*id="edit-group-tab-{name}"[^>]*>(.*?)</details>', page, re.S)
    if len(parts) != 1 or "<details" in parts[0]:
        raise ValueError(f"missing or ambiguous {name} panel")
    return parts[0]


def field(panel, label, optional=False, link=False):
    key = f'<div class="fw-bold my-1 py-1">{label}</div>'
    if optional and key not in panel:
        return None
    if panel.count(key) != 1:
        raise ValueError(f"expected a single {label} field")
    match = re.match(r'\s*<div class="provider-detail mb-3">(.*?)</div>', panel.split(key)[1], re.S)
    if not match:
        raise ValueError(f"missing value for {label}")
    if link:
        # Return only a public web address. Never follow the provider link.
        anchor = re.fullmatch(r'<a href="([^"]+)">[^<]*</a>', match[1].strip())
        url = html.unescape(anchor[1]) if anchor else ""
        host_label = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
        if re.fullmatch(rf'https?://{host_label}(?:\.{host_label})+(?:/[^\s<>"\\\x00-\x1f\x7f\ufffd]*)?', url):
            return url
        return None
    raw = re.sub(r"<br\s*/?>", " ", match[1])
    value = " ".join(html.unescape(raw).split())
    if "<" in raw or "\ufffd" in value or not value:
        raise ValueError(f"changed format for {label}")
    return value


def contact(overview, label):
    # Unreadable contact details do not invalidate the registration panels.
    try:
        return field(overview, label, optional=True, link=label == "Website")
    except ValueError:
        return None


def parse(page, url):
    page = visible_html(page)
    canonical = CanonicalLinks()
    canonical.feed(page)
    canonical.close()
    if canonical.urls not in ([url], [url.removeprefix(ROOT)]):
        raise ValueError("provider URL mismatch")
    overview = tab(page, "overview")
    registration = tab(page, "registration")
    record = {
        "provider_name": field(overview, "Provider name"),
        "provider_id": field(overview, "Provider ID"),
        "trading_names_text": field(overview, "Provider trading name", optional=True),
        "abn": field(overview, "ABN", optional=True),
        "head_office_address": contact(overview, "Head Office Address"),
        "website": contact(overview, "Website"),
        "registration_status": field(registration, "Status"),
        "category": field(registration, "Category"),
        "registration_period_text": field(registration, "Registration Period"),
        "self_accrediting_authority": field(registration, "Self Accrediting Authority"),
        "cricos_code": field(registration, "CRICOS Registration Code", optional=True),
    }
    if not re.fullmatch(r"PRV[0-9]{5}", record["provider_id"]):
        raise ValueError("unrecognised provider ID")
    meta = provenance(url, OWNER, licence=LICENCE)
    meta.update(total=1, returned=1, complete=True, warning=WARNING)
    return result_envelope([record], meta)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.teqsa.gov.au"}, timeout=12, max_bytes=2_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("slug", help="TEQSA provider page slug or full HTTPS provider URL")
    parser.add_argument("--json", action="store_true")
    meta = provenance(ROOT + "/national-register", OWNER, licence=LICENCE)
    try:
        slug = parser.parse_args(argv).slug
        if slug.startswith(ROOT + "/provider/"):
            slug = slug.removeprefix(ROOT + "/provider/").removesuffix("/")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,199}", slug):
            raise InvalidInput("supply the lowercase slug or full TEQSA provider URL")
        url = ROOT + "/provider/" + slug
        meta["source_url"] = url
        page = fetch(url)
        return parse(page, url)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Provider unknown: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify TEQSA page: {exc}", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        for key, value in data["results"][0].items():
            print(key.replace("_", " "), value or "unknown", sep=": ")
        print(WARNING)
        print(f"{OWNER} · {LICENCE}\n{meta['source_url']} · retrieved {meta['retrieved_at']}")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
