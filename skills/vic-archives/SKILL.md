---
name: vic-archives
description: "Search open digitised records in Victoria, Australia by phrase in the Public Record Office Victoria catalogue. Returns titles, series, archival references, date ranges where described and IIIF manifest links for non-commercial research. Excludes undigitised records, restricted material and image downloads."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Public Record Office Victoria"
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
  thecolab.source_url: "https://api.prov.vic.gov.au/search/query"
  thecolab.allowed_domains: "api.prov.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Digitised Victorian archives

Search Public Record Office Victoria (PROV) for a plain phrase. This site
can refuse cloud servers. Run it from a home connection. Stop on rate limits.

```bash
python3 skills/vic-archives/scripts/cli.py "Melbourne Cricket Ground" --json
python3 skills/vic-archives/scripts/cli.py "Melbourne Cricket Ground" --page 2
```

- Quote the item reference and title. A match can come from catalogue fields
  outside the title. The IIIF manifest is a metadata link for the digitised
  item. The CLI does not open images or check their availability.
- Each call reads one page of up to ten results. Pages start at 1. Give the
  page and total. `has_more` indicates later pages. `paging_complete` is
  true only if this response holds all hits. Ordering can change between calls.
- Coverage is limited to open, published records with no access restriction
  and a manifest. No match leaves wider archival coverage unknown.
- Keep the source date ranges as recorded. Null means unknown. The search
  index update time is unknown. Retrieval is UTC. See [source notes](references/source-notes.md).

## Non-commercial use only

Credit Public Record Office Victoria, [PROV collection API](https://prov.vic.gov.au/prov-collection-api).
[PROV open data](https://prov.vic.gov.au/about-uspartnerships-and-collaborations/open-data)
specifies CC BY-NC for API use. Results select fields and omit placeholder
dates. Access status does not establish reuse rights for individual items.
The fixture uses sample identifiers and titles with the observed field structure.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixtures
and a live lookup. `scripts/provenance.py` formats results.
