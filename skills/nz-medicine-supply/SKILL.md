---
name: nz-medicine-supply
description: "Search New Zealand Pharmac medicine supply notices by title and type, including shortages, brand changes and discontinuations. Get update dates and notice links. No pharmacy stock, treatment advice or funding decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Pharmac | Te Pātaka Whaioranga"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.pharmac.govt.nz/medicine-funding-and-supply/medicine-notices"
  thecolab.allowed_domains: "www.pharmac.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Pharmac medicine supply notices

Run from the skill folder. With no filters, read the full default
[medicine index](https://www.pharmac.govt.nz/medicine-funding-and-supply/medicine-notices).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --type "Supply issue"
python3 scripts/cli.py --title calcitriol --json
```

Combine a title substring and an exact tag with --title and --type.
Both filters tolerate case, accents, curly quotes and dash variations.
Title searches accept either `500mg` or `500 mg`. No units are converted.
Each matching notice keeps all its tags. The page's `type_counts` cover
the whole default index. Categories overlap. Historical searches are excluded.

When `meta.partial` is true, report `skipped_count` and `skipped`. A filter
miss on a partial listing is an error. Readable notices may still match.

Cite the notice link, updated date (NZ calendar) and UTC retrieval time.
latest_data is the newest update among matches. Individual entries may
be old. Do not infer a current shortage, resolution, stock level, alternative
treatment or availability from inclusion or absence. The linked notice has
the detail. This is separate from Pharmac consultations and funding decisions.

Exit 2 indicates invalid input or no match, 4 blocked or rate limited, 5
network failure, 6 changed or incomplete data. Never present an error as
evidence of supply.

[© Pharmac | Te Pātaka Whaioranga](https://www.pharmac.govt.nz/about-this-site/copyright).
CC BY 4.0 unless stated otherwise. Attribute Pharmac, identify changes and
make clear Pharmac does not endorse this use. Separate conditions apply to
images, logos and third-party material. See [source notes](references/source-notes.md).
