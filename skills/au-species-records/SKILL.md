---
name: au-species-records
description: "Count Australian species occurrence records by state or territory for a scientific name and event year in the Atlas of Living Australia. Includes dataset and licence totals. Excludes individual locations, population estimates and absence claims."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Atlas of Living Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://biocache-ws.ala.org.au/ws/occurrences/search"
  thecolab.allowed_domains: "biocache-ws.ala.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian species occurrence counts

Use an exact scientific name of two or three words without authorship and
the calendar year of the recorded event. Allow at least 30 seconds between
requests. This site may refuse cloud servers. It worked from a home
connection. robots.txt disallows automated access to this path; check that your use is allowed.

```bash
python3 scripts/cli.py "Phascolarctos cinereus" --year 2025 --json
python3 scripts/cli.py "Phascolarctos cinereus" --year 1900
```

- Report the year, matched name, national total and published state or
  territory counts. Retain any unassigned group. Never fill missing states
  with zeros. An unknown name or no matching records produces an error.
- Counts cover records with country Australia. These may include duplicates,
  preserved specimens or other evidence. They cannot establish population,
  abundance, absence, distribution limits or a trend. Search scope excludes
  other names and years. No individual locations or observer details are read.
- `meta.latest_data` is the event year validated against the returned query.
  No snapshot date is given. Retrieval is UTC. Historical totals may change,
  and a current year is incomplete. `paging_complete` covers the reconciled
  aggregates only.

Under the [Atlas of Living Australia terms](https://www.ala.org.au/terms-of-use/),
credit the Atlas and relevant providers and retain required acknowledgements.
Respect sensitive data restrictions. Check each dataset's specific terms
before reuse, including commercial or derivative restrictions. The returned
licence and dataset totals are separate breakdowns, with no implied mapping.

See [source notes](references/source-notes.md) for attribution and tests.
