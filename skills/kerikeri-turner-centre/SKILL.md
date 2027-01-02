---
name: kerikeri-turner-centre
description: "Find Turner Centre concerts, shows and workshops in Kerikeri, Northland, New Zealand by title or date. See local start and end times, rooms, advertised prices, booking fee wording and free entry listings. No ticket availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "kerikeri"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Turner Centre"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.turnercentre.co.nz/upcoming-events/"
  thecolab.allowed_domains: "www.turnercentre.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Turner Centre events in Kerikeri

Read the [visible programme](https://www.turnercentre.co.nz/upcoming-events/)
from this directory.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --title "Flat Bridge"
python3 scripts/cli.py --date 2027-04-16 --json
```

Use part of a title, an exact local date, or both. Title matching ignores case,
macrons and quotes and treats dashes and subtitle colons as spaces.
Use `--title ":"` to find titles containing a literal colon.
Listings change and examples can expire. A filter miss on a populated list is an error. The calendar contains a hidden no-events placeholder. Only a visible “No event found!” beside an empty list returns zero listings. A hidden placeholder alone is an error.

- Report the advertised start, end if listed, venue, date and link.
  Use Pacific/Auckland time. The page retains past dates. Exclude
  `date_passed` cards from upcoming dates. Today's events may have ended.
- Quote the NZD admission line and any qualifications in the note together.
  A fee can be extra. The venue's embedded event data can show zero for
  paid tickets and different dates and hours. Use the visible card and
  confirm with the venue. Availability and cancellations are unknown.
- Include UTC retrieval time and source. No programme revision date is
  supplied. `latest_data` is the latest verified event date. `total` counts
  all cards on this page and `returned` counts matches. Report any
  `partial` result and list `skipped`. The calendar does not cover all
  exhibitions, course sessions or shows in the region.

[Venue terms](https://www.turnercentre.co.nz/terms-conditions/) refer ticket
purchases to iTICKET terms and address venue hire and attendee photography.
No open licence for listings identified. Attribute Turner Centre and link to
the listing. MIT covers the code. See [source notes](references/source-notes.md).
