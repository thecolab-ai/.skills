---
name: south-island-iqp
description: "Look up New Zealand South Island Independent Qualified Persons (IQPs) for building warrants of fitness (BWoF). Search by listed area and optional specified system or read system descriptions by IQP number. Excludes contact details, service coverage and compliance assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "tasman,nelson,marlborough,west-coast,canterbury,otago,southland"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Timaru District Council"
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
  thecolab.source_url: "https://www.timaru.govt.nz/services/building/independent-qualified-persons/iqp-search"
  thecolab.allowed_domains: "www.timaru.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Island Independent Qualified Persons

Use Timaru District Council's [South Island register](https://www.timaru.govt.nz/services/building/independent-qualified-persons/iqp-search)
for building warrant of fitness (BWoF) lookups. **Personal, informational and
non-commercial use only.**

```bash
python3 skills/south-island-iqp/scripts/cli.py --areas --json
python3 skills/south-island-iqp/scripts/cli.py --systems --json
python3 skills/south-island-iqp/scripts/cli.py --area Timaru --system SI007 --json
python3 skills/south-island-iqp/scripts/cli.py --area Timaru --system SI009 --json
python3 skills/south-island-iqp/scripts/cli.py --area "Stewart Island" --json
```

- Use an exact area from the list, including spelling and case. This is the
  registered area. It does not show where the person will work. The register
  includes some locations outside the South Island.
- Choose a `filter_id` from `--systems` and give it to `--system` with the area.
  Quote the complete `filter_label`. The two SS7 options have different meanings.
  SI007 selects Backflow Preventers and SI009 selects Backflow Preventers -
  Inspection Only. Both show SS7 in the list. Never infer scope from SS7 alone.
  Use `--number` with the returned IQP number for the register's own system
  descriptions. A single area hit already includes these. Do not infer
  authorisation, availability or compliance from a match.
- Quote the source URL and UTC retrieval time. No record date, expiry or status
  is supplied here. `rows_on_page` counts the rows on the council response.
  `returned` counts matches. No further pages are linked. The source provides no
  independent total, so completeness is unknown.
- Exit 2 means invalid input. A search that finds nothing exits 6 and leaves
  registration unknown. The council then shows only its search form, without a
  message, and an ignored search looks the same.
  Exit 4 means blocked or throttled, 5 network failure and 6 unverified
  response. Exclude phone, email and address details.
  The site sometimes blocks cloud servers. Use a home connection if blocked.

[Council copyright](https://www.timaru.govt.nz/site-info/copyright) requires
written permission for other uses. See the [terms](https://www.timaru.govt.nz/site-info/terms-and-conditions)
and [source notes](references/source-notes.md).
