---
name: dunedin-park-hire
description: "Look up Dunedin City Council park, reserve, hall, gym and sportsground hire fees in New Zealand. Includes stall charges, minimums, bonds, free and quote-only entries. No bookings or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Dunedin City Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.dunedin.govt.nz/services/fees-and-charges/parks-and-recreation-facilities"
  thecolab.allowed_domains: "www.dunedin.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin park and facility hire charges

Run from the skill folder. Choose the council's [facilities and reserves](https://www.dunedin.govt.nz/services/fees-and-charges/parks-and-recreation-facilities)
or [sportsgrounds and gymnasium](https://www.dunedin.govt.nz/services/fees-and-charges/parks-and-recreation-sportsgrounds) schedule.

```bash
python3 scripts/cli.py facilities --search "Event Use"
python3 scripts/cli.py sportsgrounds --search "softball field" --json
python3 scripts/cli.py sportsgrounds --search tournament
```

Omit the search for all entries in the selected schedule. Search ignores
case, accents, quotes and dash variants. Search section, label, condition
or price text, including `Free` and `quoted`. Combine words across a venue
and fee, such as `gymnasium non-profit` or `Octagon stall`. Searches for
`non-profit` also find “not for profit”. Searching for `for profit`
excludes those entries. Search accepts both the council’s
spellings and “Chingford Pavilion” or “artificial turf”. Keep the original
council wording in results.

- Give the table, section, usage conditions, units and price in NZD
  including GST. Preserve the wording for school, junior and commercial
  use. A quoted rate needs a quote. Only an explicit Free entry is free.
- A null price identifies a schedule condition. Quote its full text,
  including any amount, minimum or percentage. Include related_conditions
  when a search selects a fee from the same section. No calculation,
  booking, availability, permit or infringement lookup.
- Cite the source URL, July to June fee year, council update time
  (Pacific/Auckland) and UTC retrieval time. Report the returned and
  total verified entries and identify omissions when partial.

[Dunedin City Council terms](https://www.dunedin.govt.nz/about-this-site)
say information may be used free upon request with acknowledgement.
Identify links as council pages. No framing. Third-party rights remain
with providers. No accuracy warranty. See [source notes](references/source-notes.md).
