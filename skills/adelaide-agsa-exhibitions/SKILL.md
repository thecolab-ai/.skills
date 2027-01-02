---
name: adelaide-agsa-exhibitions
description: "Look up current, upcoming, touring or past exhibitions and collection displays listed by the Art Gallery of South Australia (AGSA) in Adelaide, Australia. Read date, free entry, ticketed or touring labels. No ticket prices or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Art Gallery of South Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.agsa.sa.gov.au/whats-on/exhibitions/"
  thecolab.allowed_domains: "www.agsa.sa.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Art Gallery of South Australia exhibitions

Run from the skill folder. Select one of current, upcoming, touring or past.
Use --title for a case-insensitive substring. It accepts “and” for “&”,
plain vowels for macrons and straight quotes for curly ones. Each call reads the whole
[AGSA exhibition list](https://www.agsa.sa.gov.au/whats-on/exhibitions/).
Space requests at least five seconds apart per [robots.txt](https://www.agsa.sa.gov.au/robots.txt).

~~~bash
python3 scripts/cli.py touring
python3 scripts/cli.py upcoming --title Floating --json
python3 scripts/cli.py upcoming --title "Osaka and Kyoto"
~~~

Give the source section, title, type, advertised dates, entry or location
wording and listing link. Mention any other section sharing the link.
An exhibition can appear under touring and past simultaneously. Missing
entry terms are unknown. Ticketed gives no price or availability. Preserve
ongoing, approximate and yearless labels. Dates are local to the venue
(Australia/Adelaide, ACST or ACDT in Adelaide).

Include the source URL, UTC retrieval time, returned and total cards for
the section. The single page has no update date. Freshness and actual
opening are unknown. Mention partial results, skipped count and skipped
titles. Invalid input or no match exits 2, blocked access 4, network failure
5, and an unverifiable page or inconclusive match 6.

© Art Gallery of South Australia. No open licence for listings or commercial
reuse identified. The [copyright and reproductions policy](https://www.agsa.sa.gov.au/collection-publications/copyright-reproductions/)
covers artwork images, including permissions and fees. This lookup omits
images and captions. See [source notes](references/source-notes.md).
