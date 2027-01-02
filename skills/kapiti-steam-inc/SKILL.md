---
name: kapiti-steam-inc
description: "Look up New Zealand heritage rail excursions listed by Steam Incorporated in Kāpiti. Find featured trip dates, departure and arrival labels, headline prices and future announcements by name, station, date or trip description. Excludes complete timetables, seat availability and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "kapiti-coast"
  thecolab.category: "transport"
  thecolab.source_owner: "Steam Incorporated"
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
  thecolab.source_url: "https://steaminc.org.nz/book-train-trip/"
  thecolab.allowed_domains: "steaminc.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Steam Incorporated heritage rail trips

Read the [operator’s index](https://steaminc.org.nz/book-train-trip/) from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --find Blenheim
python3 scripts/cli.py --find Paekākāriki --json
```

Omit `--find` for all featured cards and “Coming up next” announcements.
Search titles, displayed departure and arrival labels, headline dates,
additional departures and trip descriptions. Matching ignores case, accents,
quotes and dash styles. Try `--find "3 April"` for “3rd April”. Each listing
counts once. No match on a populated index is an error.

- Explain which fields matched using `matched_fields`. A `description_match`
  is a sentence mentioning the search text. A place mentioned there may be
  a destination or attraction. It does not establish a boarding stop.
- If `partial` is true, report `skipped_count` and the affected listings
  in `skipped`. No usable matches with skipped listings exits 6.
- Cite the title, listed date, details link if present, index URL, last modification date and UTC retrieval. Preserve “from”, “Varies” and any family definition. Prices are dollars ($) as displayed. The index omits a currency code.
- Dates and times are local to New Zealand (Pacific/Auckland). `date_passed` compares only the headline day with the local calendar date. A broad departure label leaves the day and flag null. Announcements have no fare or time fields.
- Never treat the index as a full timetable. Include the full `upcoming_departures` line when present, even on a past headline. Leave missing years and times unknown. Other departures may be absent from the index. [Kaikōura Coast Express](https://steaminc.org.nz/book-train-trip/kce/) lists additional dates. A starting fare can be for a different station from the printed departure, as on [The Spiral Spectacular](https://steaminc.org.nz/book-train-trip/sspec/). Current prices, operation and seats are unknown.

© Steam Inc. The [travel conditions](https://steaminc.org.nz/about-us/terms-and-conditions-of-travel/) concern passenger travel. No open licence was identified. Check permission for reuse. The skill reads only the index and never uses ticket links or submits forms. See [source notes](references/source-notes.md).

An empty tour or announcement section is reported separately. An index with neither tours nor announcements exits 6.
