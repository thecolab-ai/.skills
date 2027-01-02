"""Read guidance pages of the Disability Support Services website."""
from __future__ import annotations

from urllib.parse import urljoin

from provenance import provenance
from runner import SourceChanged, nzfetch
import sections
import web

HOST = "www.disabilitysupport.govt.nz"
ROOT = f"https://{HOST}"
OWNER = "Disability Support Services, Ministry of Social Development"
LICENCE = "CC BY 4.0"


def source(path):
    return provenance(ROOT + path, OWNER, licence=LICENCE)


def load(name, path, title_words, *, files=None):
    """One page: its name, address, day and sections."""
    page = web.get(ROOT + path, {HOST})
    title, parts = sections.read(page, web.one(page, "main", "main part"), files=files)
    if not web.matches(title_words, title):
        raise SourceChanged(f"The {name} page is now headed {title!r}.")
    if not parts:
        raise SourceChanged(f"The {name} page has a title but no text.")
    stamps = page.find(".msd_published time")
    return {"page": name, "title": title, "url": ROOT + path, "parts": parts,
            "page_updated": web.day(stamps[0].get("datetime")[:10]) if stamps else None}


def several(pages):
    """(the pages that could be read, the ones that could not). None at all is a failure."""
    read, skipped, first = [], [], None
    for name, (path, title_words) in pages.items():
        try:
            read.append(load(name, path, title_words))
        except (nzfetch.FetchError, ValueError) as exc:
            first = first or exc
            skipped.append({"record": name, "reason": str(exc)})
    if not read:
        raise first
    return read, skipped


def row(page, part):
    """One section with the page it came from."""
    out = {"heading": part["heading"]}
    if part["under"]:
        out["under"] = part["under"]
    out["text"] = part["text"]
    if part.get("table"):
        out["table"] = part["table"]
    if part.get("files"):
        out["documents"] = [{"title": title, "url": urljoin(ROOT, address)} for title, address in part["files"]]
    return out | {"page": page["page"], "page_updated": page["page_updated"], "url": page["url"]}


def meta(pages, skipped, rows):
    """What was read, how old it is and what is missing."""
    out = source(pages[0]["url"].removeprefix(ROOT))
    out["warnings"] = []
    if skipped:
        out["skipped"] = skipped
        names = ", ".join(gap["record"] for gap in skipped)
        out["warnings"].append(f"Partial answer: these pages could not be read, so what they say is missing: {names}.")
    undated = [page["page"] for page in pages if not page["page_updated"]]
    if undated:
        out["warnings"].append(f"No update date is shown on: {', '.join(undated)}.")
    out["pages_read"] = [{key: page[key] for key in ("page", "title", "page_updated", "url")} for page in pages]
    days = [page["page_updated"] for page in pages if page["page_updated"]]
    if days:
        out["latest_data"], out["oldest_page"] = max(days), min(days)
        out["latest_data_is"] = "day the newest page read here was last updated"
    out["total"] = len(rows)
    return out
