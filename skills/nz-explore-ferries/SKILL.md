---
name: nz-explore-ferries
description: "Check New Zealand Explore Group ferry timetables and standard return prices for Auckland to Rotoroa Island, Man O’ War, Tiritiri Matangi or Coromandel, and Paihia or Russell to Otehei Bay. No live availability, reservations or trip planning."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,waikato,northland"
  thecolab.category: "transport"
  thecolab.source_owner: "Explore Group"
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
  thecolab.source_url: "https://www.exploregroup.co.nz/"
  thecolab.allowed_domains: "www.exploregroup.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Explore Group ferries

Read the recurring schedules and advertised return prices from one Explore Group
route page. Run from this skill directory.

```sh
python3 scripts/cli.py coromandel --json
python3 scripts/cli.py rotoroa
python3 scripts/cli.py tiritiri --json
python3 scripts/cli.py man-o-war
python3 scripts/cli.py otehei --json
```

Use the published day and season labels as written. These pages have no clear
effective date or year (`meta.latest_data` is null). Times assume Pacific/Auckland.
There is no check for cancellations, holiday overrides, seats or specific dates.
An unlisted day or unpriced leg is unknown.

- Coromandel has two departure points and a separate Friday express. Keep
  “not available” cells and the Friday return restriction.
- Rotoroa and Man O' War show time ashore and arrival back in Auckland.
- Tiritiri includes the intermediate Gulf Harbour times in each direction.
- Otehei lists departures by origin. Keep the asterisks and limited-service
  note with the times. The page does not clearly link individual trips.

JSON has one row per timetable line or origin in `results`. Read `meta` alongside
it for `return_fares` with category conditions, operating season, departure
point, general duration, warnings, row total, paging completeness, source and
UTC retrieval time. The duration may differ for express trips. Prices are
displayed NZD for the main return product. Other boarding points, one-way
tickets and add-ons are outside this lookup. See [source notes](references/source-notes.md).

## Access and terms

© Explore Group. [General terms](https://www.exploregroup.co.nz/general-terms-conditions/)
state prices include 15% GST and may change without notice. Children aged 5–15
must be accompanied by a paying adult. Under-fives travel free and must be
included when booking. No open licence was found. Use for reference only.
For named training crawlers, [robots.txt](https://www.exploregroup.co.nz/robots.txt)
disallows automated access to this path. Check that your use is allowed.
The default group allows access and signals no AI training.
