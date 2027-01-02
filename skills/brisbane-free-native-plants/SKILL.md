---
name: brisbane-free-native-plants
description: "Look up plant species, growing requirements, size groups and wildlife listed in Brisbane City Council’s Free Native Plants program in Queensland, Australia. Excludes real-time nursery stock, growing advice, eligibility and voucher applications."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/free-native-plants-species"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au,www.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane Free Native Plants

Use Python 3.10+ with internet access from this skill directory.

```sh
python3 scripts/cli.py --species Grevillea
python3 scripts/cli.py --type groundcovers --attracts frogs --json
python3 scripts/cli.py --json
```

Combine case-insensitive substring filters on common or botanical name, plant type
and wildlife. All filters must match the same row. Read the size group with the
growing description. Grevillea has separate small and medium shrub entries.
Preserve seasonal labels, metres and centimetres as published.

Report the [program list](https://www.brisbane.qld.gov.au/environment-and-water/plants--trees-and-gardening/free-native-plants-program)
with the dataset modification and retrieval timestamps (UTC). Stock varies and
substitutions are possible. The list cannot confirm availability or suitability.

JSON includes `results` and `meta`. Give the returned and total row counts,
any age warning and any skipped rows when `partial` is true. Exit 2 means invalid
input or no match, 4 blocked or rate limited, 5 fetch failure and 6 unverifiable
data. See [source notes](references/source-notes.md).

[Free Native Plants — Species](https://data.brisbane.qld.gov.au/explore/dataset/free-native-plants-species/)
© Brisbane City Council 2025, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Text whitespace normalised. Retain attribution when reusing the data.

The [data portal's robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to the dataset metadata and export paths.
The rule for `User-agent: *` is `Disallow: /api/`. Check that your use is allowed.
