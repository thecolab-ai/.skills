---
name: brisbane-tenders
description: "Search Brisbane City Council closed tenders and awarded contracts in Australia by RFx, title or awarded supplier. Returns approval month, estimated or maximum value wording, potential term and optional respondents. No open tenders or actual spend."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "government"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://www.brisbane.qld.gov.au/business/council-tenders-and-market-led-proposals/current-tenders/closed-and-awarded-tenders"
  thecolab.allowed_domains: "www.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane closed tenders and awards

Use the [Council register](https://www.brisbane.qld.gov.au/business/council-tenders-and-market-led-proposals/current-tenders/closed-and-awarded-tenders)
from the skill folder. Supply one case-insensitive substring. Searches
accept `and` for `&` and spaces or dashes after CW and Doc.

```bash
python3 scripts/cli.py closed "Mowbray Park"
python3 scripts/cli.py awarded CW31051 --json
python3 scripts/cli.py awarded "Brenntag Australia"
python3 scripts/cli.py awarded CW28481 --include-respondents --json
```

- `closed` searches title and details including RFx identifiers. Report the
  listed closing date. These records are listed for evaluation. The page
  cannot establish whether evaluation is still underway.
- `awarded` searches RFx/title and the **Awarded to** column.
  `--include-respondents` also displays the response column as
  `respondents` for each matching contract. This column can contain a
  procurement note. It never determines matches or identifies winners.
  Preserve every category and awardee in
  a matched row. Give approval month, value wording and potential maximum
  term. A schedule of rates is not a dollar value. Do not equate estimates,
  maxima or revenue contracts with expenditure or allocate a value among
  named suppliers. Assume AUD, GST treatment unknown unless specified.
- Dates are Brisbane local calendar dates (AEST, UTC+10). Cite the source,
  UTC retrieval time, latest section date or month and returned count out
  of total. The page update date is unknown. All displayed tables are read
  for the selected section. Older awards appear despite the page describing
  12 months. Historical coverage is incomplete. An absent result does not
  establish that a contract was never awarded.
- Report stale warnings and partial results, including the number and names
  or positions of skipped rows. Empty terms or values are unknown.

[© Brisbane City Council 2016](https://www.brisbane.qld.gov.au/about-council/governance-and-strategy/privacy-and-legal).
Council material is CC BY 4.0 except insignia, branding, trademarks and
where otherwise indicated. Retain related notices. Third-party rights
can differ. This lookup filters and reformats table entries.
See [source notes](references/source-notes.md).

An award period marked with six N/A cells has no listed tenders. If all
periods are marked this way the lookup exits 0. Procurement status is unknown.
