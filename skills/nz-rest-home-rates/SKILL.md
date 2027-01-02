---
name: nz-rest-home-rates
description: "Look up New Zealand maximum weekly residential aged care contributions by published territorial region or 2023 statistical area (SA2) name or code. Ministry of Health 2026–27 notice for contracted care in rest homes and continuing care hospitals. No address matching, subsidy or personal assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ministry of Health"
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
  thecolab.source_url: "https://www.health.govt.nz/publications/maximum-contribution-applying-in-each-region-from-1-july-2026"
  thecolab.allowed_domains: "www.health.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ rest home maximum contributions

Use the [Ministry of Health 2026–27 notice](https://www.health.govt.nz/publications/maximum-contribution-applying-in-each-region-from-1-july-2026)
for contracted long-term residential aged care. Filter by part of a published
region name (case and macrons ignored) or an exact 2023 SA2 code
(optionally prefixed with SA2). Omit the query for both tables in full.
Exact names appear first. Distinguish Palmerston from Palmerston North City
and report multiple matches when the place is ambiguous.

```bash
python3 skills/nz-rest-home-rates/scripts/cli.py "Far North" --json
python3 skills/nz-rest-home-rates/scripts/cli.py 101900 --json
python3 skills/nz-rest-home-rates/scripts/cli.py Wanaka --json
```

- Report the notice period, table part, region, any SA2 code and the maximum
  weekly contribution in NZD including GST. Amounts are decimal strings.
  Include `meta.scope` and `meta.exception_rule` with the figures.
- Part 2 overrides Part 1 for facilities in the listed statistical areas.
  A district search does not expand into nearby statistical areas. Published
  region names may differ from today's council names. The facility location
  matters. Whanganui also finds the printed Wanganui District spelling.
  Keep the published name. Include the Ministry’s link to the Geographic
  Boundary Viewer when relevant. No match leaves the rate unknown.
- The CLI cannot locate a facility, determine a subsidy, assess an individual
  or price extra services. It reads only this notice and cannot detect a
  superseding notice elsewhere. Confirm the facility's rate with the provider.
- `latest_data` is the NZ publication date. `effective_from` is separate.
  Retrieval is UTC. `listed` counts both tables before filtering and `total`
  counts verified matches. Report any partial warning including `skipped`
  and `skipped_rows`. Omit `--json` for text.

[Ministry of Health copyright](https://www.health.govt.nz/about-this-site/copyright)
applies. Crown material is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise stated. Images, logos, marks and third-party material are
excluded. Credit the Ministry, link the licence and state changes. The CLI
filters and reformats published amounts. See [source notes](references/source-notes.md).

The Ministry’s robots.txt excludes /search/ and /search? URLs. This lookup reads the published notice directly.
