---
name: hawkes-bay-splash-planet
description: "Look up Splash Planet in Hastings, Hawke’s Bay, New Zealand. Use for summer opening hours, closures, queue closing, ride height, age and weight restrictions, spectator wristbands and supervision ratios. No live availability, prices or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Splash Planet"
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
  thecolab.source_url: "https://www.splashplanet.co.nz/hours"
  thecolab.allowed_domains: "www.splashplanet.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Splash Planet summer hours and ride rules

Run in the skill directory. Each command reads one public page from Splash Planet in Hastings.

```bash
python3 scripts/cli.py hours --json
python3 scripts/cli.py rules
```

- [Hours](https://www.splashplanet.co.nz/hours) gives all published summer periods in Pacific/Auckland time. The inclusive `start_date` and `end_date` use the season year and printed weekdays. Include the notices for each relevant period, especially weekends, school groups, fully booked dates and closures. No live opening confirmation, dry Play Park timetable or booking capacity.
- [Rules](https://www.splashplanet.co.nz/plan-your-day/ride-restrictions) returns the undated usual summer height, weight, wristband, supervision, ratio and ride closing sections together. The queue notice gives no exact cut-off. Keep any shorter hours on the timetable with the answer. Preserve cm, kg, ages in years, accompaniment, combined limits and exceptions. Keep passenger and driver conditions distinct. Quote the applicable rules without deciding eligibility.
- Include the source URL, date information, UTC retrieval time and uncertainty note. When `meta.partial` is true, report `skipped_count` and `skipped`. Never infer a missing limit or opening time. Both commands accept `--json`. See [source notes](references/source-notes.md) for coverage and errors.

The [copyright notice](https://www.splashplanet.co.nz/hours) reserves copyright in portions of the data, pages and other materials to Splash Planet or the respective provider. No open licence is stated. The publisher disclaims liability for accuracy and currency.
