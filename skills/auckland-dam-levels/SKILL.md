---
name: auckland-dam-levels
description: "Check how full Auckland’s drinking water dams are, including total storage, the published historical average and individual Hūnua and Waitākere dam levels from Watercare in New Zealand. Excludes water restrictions and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Watercare Services Limited"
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
  thecolab.source_url: "https://www.watercare.co.nz/home/about-us/what-we-do/water-collection-treatment-and-monitoring/water-levels-of-the-dams"
  thecolab.allowed_domains: "www.watercare.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland drinking water storage

Run from the skill folder. Each lookup reads one public Watercare chart snapshot.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --dam "Upper Huia"
python3 scripts/cli.py --dam Waitākere --json
```

- Omit `--dam` to see all ten published names. Use an exact name, ignoring accents
  and case. The filter applies only to individual readings in `results`.
- Report each dam's `full_percent` as a percentage of its own capacity. The
  combined, last week and average percentages in `meta` always refer to the
  whole system. Use Watercare's combined figure directly. Dam sizes differ.
- Quote `meta.latest_data` and the warning with each answer. The page shows an
  offset-free local time, interpreted here as Pacific/Auckland. Retrieval is UTC.
  The embedded snapshot can lag the interactive chart. Readings older than
  three hours carry an extra warning and those over 36 hours fail.
- The average's baseline is uncertain. Page text mentions three years while
  the chart has labelled the comparison 1991–2020. Avoid assigning a period.
  These readings cannot establish water restrictions or drinking water quality.

[Watercare's terms](https://www.watercare.co.nz/home/about-us/our-organisation/terms-of-use)
describe uncontrolled instrument data with no guarantee of accuracy. Copyright
Watercare Services Limited. Personal, informational or non-commercial use is
permitted. Seek permission for commercial use. Reproduce accurately, preserve
context, and acknowledge the source and copyright when sharing. Third-party
material is excluded.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixture
checks and one live lookup.
