---
name: au-international-air-traffic
description: "Look up historical monthly Australian international airline passenger numbers, freight and mail tonnes by Australian city, overseas port or country. Includes trans-Tasman airport pairs and inbound, outbound and total traffic. No domestic flights, non-stop route inference, timetables or live operations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Bureau of Infrastructure and Transport Research Economics (BITRE)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.gov.au/data/dataset/international-airlines-traffic-by-city-pairs"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian international air traffic

Use `scripts/cli.py` for one **historical** month of scheduled international
airline traffic. Use published names (case insensitive) for optional filters.
Omit them to discover the port and country labels in that month.

```bash
python3 skills/au-international-air-traffic/scripts/cli.py --month 2026-06 --australian-port Sydney --country "New Zealand"
python3 skills/au-international-air-traffic/scripts/cli.py --month 2026-06 --foreign-port Auckland --json
```

- `--month YYYY-MM` uses BITRE's reporting month without timezone conversion.
  Inbound is **to Australia**, outbound is **from Australia**. Each pair has
  passenger counts and metric tonnes of freight and mail, including the
  source's two-way totals. Keep these units and directions explicit.
- Ports indicate where traffic boarded and disembarked within a flight
  number. Intermediate stops are possible, and journeys may continue past
  that port. The country is the overseas port's country.
- JSON `meta.latest_data` is the newest month in the CSV. Publication can
  lag by months. Use each row's month, UTC retrieval time, `meta.attribution`
  and warnings. `total` counts all matching rows from one unpaged CSV.
- Preserve historical caveats. Mail is partial in 1985–1988. Qantas reporting
  changed in January 2003. Carrier reporting gaps and estimates affect some
  months in 2000–2014. See [source notes](references/source-notes.md).
- Exit 2 means invalid input or no published match. Missing pairs are unknown.
  Blocks exit 4, network failures 5 and incomplete or changed responses 6.

[BITRE on data.gov.au](https://data.gov.au/data/dataset/international-airlines-traffic-by-city-pairs)
publishes the data under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
The [site terms](https://data.gov.au/about#terms-of-use) require lawful use
and attribution without implying endorsement. Retain the supplied credit
and indicate any changes when reusing the data.
