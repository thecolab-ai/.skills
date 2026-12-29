#!/usr/bin/env python3
"""Read Melbourne Triple R's published schedule for a broadcast date."""
import argparse
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.rrr.org.au"
ROOT = "https://" + HOST
URL = ROOT + "/explore/schedule"
OWNER = "Triple R Broadcasters Ltd"
ZONE = "Australia/Melbourne"
NOTE = "Published schedule only. Future slots may change. Episode links do not guarantee playback."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


class Schedule(HTMLParser):
    """Keep the programme heading separate from its on-air badge and episode summary."""

    def __init__(self, page):
        super().__init__()
        self.dates, self.cards, self.stack = [], [], []
        self.has_next = False
        self.input_dates = []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "next" in (attrs.get("rel") or "").lower().split():
            self.has_next = True
        if tag == "input" and "calendar__hidden-input" in (attrs.get("class") or "").split():
            self.input_dates.append(attrs.get("value"))
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        classes = (attrs.get("class") or "").split()
        _, hidden, card, field = self.stack[-1] if self.stack else ("", False, None, None)
        hidden = (hidden or tag in ("del", "s", "strike", "template", "script", "style", "noscript")
                  or "hidden" in attrs or (attrs.get("aria-hidden") or "").lower() == "true"
                  or {"hide-from-all", "hidden", "d-none", "flag-label"}.intersection(classes)
                  or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", attrs.get("style") or "", re.I))
        if not hidden and "data-view-schedule-calendar" in attrs:
            self.dates.append(json.loads(attrs["data-view-schedule-calendar"])["selectedDate"])
        if "list-view__item" in classes or "data-timeslot-start" in attrs or "data-timeslot-end" in attrs:
            card = dict(start=attrs.get("data-timeslot-start"), end=attrs.get("data-timeslot-end"),
                        title=[], label=[], links=[], credits=[])
            self.cards.append(card)
            field = None
        if card is not None and not hidden:
            if "list-view__date-label" in classes:
                field = "label"
            elif "list-view__meta" in classes:
                group = []
                card["credits"].append(group)
                field = ("meta", group)
            elif isinstance(field, tuple) and field[0] == "meta" and "list-view__meta-item" in classes:
                item = []
                field[1].append(item)
                field = item
            elif tag == "a" and "list-view__anchor" in classes:
                field = ("anchor", attrs.get("href"))
            elif tag == "h2" and isinstance(field, tuple) and field[0] == "anchor":
                card["links"].append(field[1])
                field = "title"
        self.stack.append((tag, hidden, card, field))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self.stack:
            _, hidden, card, field = self.stack[-1]
            if not hidden and field in ("title", "label"):
                card[field].append(data)
            elif not hidden and isinstance(field, list):
                field.append(data)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    # Compare decoded pairs including repeats, allowing reordered or re-encoded parameters.
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(expected.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the source or request parameters")
    return body.decode("utf-8", "replace")


def local(value, zone):
    if not re.fullmatch(r"[0-9-]{10}T[0-9]{2}:[0-9]{2}:00\+(?:10|11):00", value):
        raise ValueError("Invalid timestamp")
    stamp = datetime.fromisoformat(value)
    if stamp.astimezone(zone).utcoffset() != stamp.utcoffset():
        raise ValueError("Invalid Melbourne offset")
    return stamp


def parse(page, day, meta):
    schedule = Schedule(page)
    if ("</html>" not in page or schedule.dates != [day.isoformat()] or schedule.has_next
            or (schedule.input_dates and schedule.input_dates != schedule.dates)):
        raise ValueError("Missing or incomplete broadcast day")
    if not schedule.cards:
        visible = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.I | re.S)
        panels = re.findall(r'<div\b[^>]*data-view-timeslot-list=""[^>]*>(.*?)</div>', visible, re.S)
        if ("</html>" not in visible or "\ufffd" in visible
                or len(panels) != 1 or panels[0].strip()
                or '<div class="list-view" data-view-timeslot-list="">' not in visible
                or re.search(r"list-view__anchor|pagination|unavailable|unable to load|failed to load|maintenance|\berror\b", visible, re.I)):
            raise ValueError("Missing or unreadable time slots")
    zone = ZoneInfo(ZONE)
    first = datetime(day.year, day.month, day.day, 6, tzinfo=zone)
    finish = first + timedelta(days=1)
    rows, skipped, skipped_titles = [], [], {}
    expected, gap = first, False
    for pos, card in enumerate(schedule.cards, 1):
        title = " ".join("".join(card["title"]).split())
        try:
            start, end = local(card["start"], zone), local(card["end"], zone)
            path, = card["links"]
            label = str(start.hour % 12 or 12) + (f":{start.minute:02}" if start.minute else "")
            label += "am" if start.hour < 12 else "pm"
            if (not title or "\ufffd" in title or not first <= start < end <= finish
                    or start < expected or "".join(card["label"]).strip() != label
                    or not re.fullmatch(r"/explore/programs/[\w-]+(?:/episodes/[\w-]+)?", path)):
                raise ValueError("Unverified slot")
        except (ValueError, TypeError, OverflowError):
            skipped.append(f"Slot {pos}")
            if title and "\ufffd" not in title:
                skipped_titles[skipped[-1]] = title
            continue
        gap |= start != expected
        expected = end
        # Only pair a label and a name from the same visible metadata block.
        credits = []
        for group in card["credits"]:
            items = [" ".join("".join(item).split()) for item in group]
            if items and items[0] == "Presented by":
                credits.append(items[1] if len(items) == 2 else "")
        presenter = credits[0] if len(credits) == 1 and credits[0] and "\ufffd" not in credits[0] else None
        rows.append(dict(title=title, start=start.isoformat(), end=end.isoformat(), url=ROOT + path,
                         presenter=presenter))
    gap |= expected != finish
    meta.update(latest_data=day.isoformat(), timezone=ZONE, total=len(schedule.cards), returned=len(rows),
                skipped=skipped, skipped_titles=skipped_titles, skipped_count=len(skipped),
                coverage_gap=gap, partial=gap or bool(skipped),
                paging_complete=True, note=NOTE)
    if not schedule.cards:
        meta["note"] += " No slots listed. Broadcast programming is unknown."
    elif not rows:
        return error_envelope(6, "No verified Triple R slots for this date", meta)
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("day", help="Broadcast day YYYY-MM-DD in Melbourne, starting at 6 am")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        value = parser.parse_args(argv).day
        try:
            day = date.fromisoformat(value)
            if day.isoformat() != value or day == date.max:
                raise ValueError
        except ValueError:
            raise Invalid("Use a valid YYYY-MM-DD with a following day")
        url += "?date=" + value
        page = fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
        return parse(page, day, provenance(url, OWNER))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Melbourne time zone data required", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify Triple R schedule ({exc})", provenance(url, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    titles = m.get("skipped_titles", {})
    skipped = [f"{key} ({titles[key]})" if key in titles else key for key in m.get("skipped", [])]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], *skipped, file=sys.stderr)
    else:
        print(m["source_url"], "retrieved", m["retrieved_at"], ZONE, m["note"])
        print("Slots", m["returned"], "of", m["total"], "Partial" if m["partial"] else "Complete")
        if m["partial"]:
            print("Coverage gap", m["coverage_gap"], "Skipped", m["skipped_count"], *skipped)
        for row in doc["results"]:
            print(row["start"], "to", row["end"], row["title"], row["url"])
            if row["presenter"]:
                print("  Presented by", row["presenter"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
