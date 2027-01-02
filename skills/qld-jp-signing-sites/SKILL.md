---
name: qld-jp-signing-sites
description: "Look up public Justice of the Peace (JP) and Commissioner for Declarations (Cdec) signing sites in Queensland, Australia. Find addresses, regular hours and closure notices by suburb, postcode or venue. No individual contacts, bookings or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Queensland Government"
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
  thecolab.source_url: "https://www.qld.gov.au/justice/justices-peace-jps/find-jp-or-cdec"
  thecolab.allowed_domains: "www.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland JP and Cdec signing sites

Find public venues where volunteer Justices of the Peace and Commissioners
for Declarations witness or certify documents. This covers the Queensland
Government community directory. It excludes the separate after-hours list
and registration checks.

```bash
python3 skills/qld-jp-signing-sites/scripts/cli.py search "Capalaba Library"
python3 skills/qld-jp-signing-sites/scripts/cli.py search 4000 --json
python3 skills/qld-jp-signing-sites/scripts/cli.py search Bulimba --json
python3 skills/qld-jp-signing-sites/scripts/cli.py search --bbox 153,-27.5,153.1,-27.4 --limit 3 --format geojson
```

Search by a case-insensitive part of a name or suburb, exact four-digit
postcode or inclusive WGS84 point-in-box filter. Filters combine locally.
`--bbox` takes west,south,east,north in degrees and GeoJSON uses longitude
then latitude. The result limit defaults to 10 (range 1–500). Check
`meta.matched`, `returned` and `complete` before listing all matches.

**Include page notices and local exceptions with the hours.** Read
`meta.page_notices`, `services`, `closure` and `description` first. Some
sessions only occur on particular weeks. Keep both `operating_hours` text
and the `hours` weekday table (morning, afternoon). Times are Queensland
AEST (UTC+10 year-round). Null means no value supplied. If these disagree,
report that and link the venue. Never infer live availability.

`meta.latest_data` is the page modification date. Each venue has a separate
`listing_updated` timestamp with no stated zone. Quote it as supplied.
Include the venue URL, dates and retrieval time in the answer.

[Directory](https://www.qld.gov.au/justice/justices-peace-jps/find-jp-or-cdec) extracts
© The State of Queensland 1995–2026. [Copyright terms](https://www.qld.gov.au/legal/copyright)
apply [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
noted. Keep the copyright notice, credit the State of Queensland and identify
changes. See [source notes](references/source-notes.md) for parsing and checks.
