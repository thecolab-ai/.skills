---
name: fiordland-southern-discoveries
description: "Look up Southern Discoveries starting prices in NZD, durations, departure groups, food options and transport for Milford Sound, Queenstown, Te Anau and Wanaka in New Zealand. No live seats, departure timetable, booking or personalised quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland,otago"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Southern Discoveries"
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
  thecolab.source_url: "https://www.southerndiscoveries.co.nz/compare/"
  thecolab.allowed_domains: "www.southerndiscoveries.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Southern Discoveries experiences

Use the [public comparison page](https://www.southerndiscoveries.co.nz/compare/)
to look up advertised starting prices, durations and transport. Run from this directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --destination "Milford Sound" --search "Nature Cruise"
python3 scripts/cli.py --search "Air Milford" --json
python3 scripts/cli.py --departure "Te Anau" --search "Small Group"
```

With no filters return every comparison entry. Combine a case-insensitive
title substring with an exact destination such as Milford Sound, Queenstown,
Te Anau or Wanaka. Title searches treat “and” and “&” alike and ignore
commas. Use `--departure` for an exact departure menu group.
Destination is the comparison category. Report both the
departure menu groups and the separate journey departure field (null if
shown as a dash). Surface any `departure_warning`. A menu group alone
does not confirm a departure or rate from that town.

- Quote `from_nzd` as a starting price including GST. The page has no known
  price date. Age, travel date, starting point and availability at that price
  are unverified. No booking or checkout requests are made.
- Quote `food_options` with departure, purchase and preorder conditions.
  Options may cost extra. Null means no readable menu was supplied.
- Keep the main experience, outbound and return durations separate from
  `total_duration_label`. The latter may describe just the drive, exclude
  driving, or show seasonal times. Preserve all qualifiers. Times are local
  to New Zealand (Pacific/Auckland).
- Cite the source URL and UTC retrieval time. The single page may include
  the same title or product link in multiple categories. Report counts as
  entries, including named skips if partial.

Exit 2 indicates bad input or a filter miss on a populated list, 4 blocked or rate limited, 5 a fetch
failure and 6 an unverifiable comparison or no verified match in partial data.

The [operator's terms](https://www.southerndiscoveries.co.nz/terms-of-use/)
specify NZD including GST and allow changes to prices and timetables without
notice. No open licence for site content was found. See
[source notes](references/source-notes.md).
