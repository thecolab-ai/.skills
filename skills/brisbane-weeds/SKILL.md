---
name: brisbane-weeds
description: "Search Brisbane City Council weed records in Queensland, Australia by family, flower colour, foliage, leaf form, arrangement, growth type or name. Returns botanical names, aliases, origin, deciduous flag and flowering times. No identification verdicts or control advice."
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/brisbane-weeds"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane weed records

Run from the skill folder with Python 3.10+ and network access.
Use the council's published descriptions to
find records that share plant traits. A match cannot identify a specimen.

```bash
python3 scripts/cli.py --name "prickly pear"
python3 scripts/cli.py --name-text "S. babylonica" --json
python3 scripts/cli.py --family Cactaceae --foliage green --foliage grey
python3 scripts/cli.py --type aquatic --flower purple --leaf-form simple --json
python3 scripts/cli.py --json
```

- `--name` searches common names, botanical names and aliases. It accepts
  genus initials like `O. elata` and hybrid × or x. It accepts a complete
  botanical label but skips “other than” exclusions for partial matches.
  Use `--name-text` to search the original name fields including exclusions.
  A mention in an exclusion does not mean the species is listed as a weed.
  Keep the full botanical label in answers.
  Several records can share a common name.
- Combine exact `--family`, `--type`, `--leaf-form`, `--arrangement`, `--flower` and
  `--foliage` labels on the same record. Repeated filters must all match.
  Colours match a single listed
  value, so “green” alone does not match “bluish-green”. All searches
  ignore case, accents, apostrophes and dash style. Omit filters for the full list and available labels.
- A null field means unknown. Keep flowering times as printed. No legal
  classification, reporting requirements or control recommendations.
- Report source, dataset update date (Brisbane AEST, UTC+10), UTC retrieval
  time, returned and total counts and warning. If `partial`, name the
  skipped entries and count even for filtered results.

[Brisbane weeds](https://data.brisbane.qld.gov.au/explore/dataset/brisbane-weeds/)
© Brisbane City Council 2022, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit council, link the licence and identify changes. Fields are selected,
renamed, decoded from HTML entities and normalised for whitespace. See [source notes](references/source-notes.md).

The [data portal's robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to the dataset metadata and export paths.
The rule for `User-agent: *` is `Disallow: /api/`. Check that your use is allowed.
