---
name: au-apra-insurers
description: "Search Australia’s APRA insurer registers by entity name for general insurance authorisations, run-off and revocations, life insurers, friendly societies or private health fund membership restrictions. Excludes product cover, individual eligibility and brand lookups."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Prudential Regulation Authority"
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
  thecolab.source_url: "https://www.apra.gov.au/registers"
  thecolab.allowed_domains: "www.apra.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian insurer registers

Search one [APRA register](https://www.apra.gov.au/registers) by a literal
part of the entity name. Matching ignores case and includes former names
where printed. A consumer brand may differ from the insurer.

```bash
python3 skills/au-apra-insurers/scripts/cli.py general "Commonwealth Steamship"
python3 skills/au-apra-insurers/scripts/cli.py general "Allianz Australia" --json
python3 skills/au-apra-insurers/scripts/cli.py life QInsure --json
python3 skills/au-apra-insurers/scripts/cli.py health "National Health Benefits" --json
```

- Quote the full name, section and page update date together. General
  insurance tables distinguish new or renewal business, run-off only,
  revocations since 1 January 2002 and deregistrations. Keep repeated entries
  and differing dates. Notice links are returned without fetching documents.
  Lloyd's operations are outside these tables.
- Life companies and friendly societies have separate sections. A page may
  be over a year old. Current standing is unknown.
- Health returns membership type, jurisdictions and restriction text where
  supplied. Formatting and list numbering can be lost. Refer to the register
  for exact wording. Never decide membership eligibility or cover.
- All matches are returned in page order. Counts refer to entries, including
  repeated names. No match leaves registration unknown. Dates are calendar
  dates with no stated zone. Retrieval time is UTC.

© Australian Prudential Regulation Authority 2024. [APRA copyright](https://www.apra.gov.au/copyright)
provides [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except the
Commonwealth Coat of Arms, APRA and APRA Connect logos and protected third-party
material. Results are filtered and reformatted. See the [disclaimer](https://www.apra.gov.au/disclaimer)
and [source notes](references/source-notes.md).

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live
checks. `scripts/provenance.py` supplies the result and error formats.

APRA robots.txt excludes /search/ and /search? paths, which this command avoids.
