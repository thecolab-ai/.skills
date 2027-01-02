---
name: nz-geomagnetic-activity
description: "Look up recent local New Zealand geomagnetic activity at six MANA magnetometers using the University of Otago half-hour H30 index. For non-commercial reference only. Excludes aurora forecasts, global Kp, alerts and measured field strengths."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "University of Otago Space Physics Group"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://solartsunami.otago.ac.nz/data.html"
  thecolab.allowed_domains: "solartsunami.otago.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Local geomagnetic activity

Use for private, non-commercial reference to the [MANA dashboard](https://solartsunamis.otago.ac.nz/mana/data/).
Its local H30 index is dimensionless. It does not predict whether an aurora will be visible.

```bash
python3 skills/nz-geomagnetic-activity/scripts/cli.py Awarua
python3 skills/nz-geomagnetic-activity/scripts/cli.py "Quartz Range" --last 6 --json
python3 skills/nz-geomagnetic-activity/scripts/cli.py eyr --last 48 --json
```

Choose one station by name or code, ignoring case.

| Station | Code | Area |
|---|---|---|
| Awarua | awa | Southland |
| Swampy | swa | Dunedin |
| Eyrewell | eyr | Canterbury |
| Quartz Range | qua | Golden Bay |
| Black Stump | bst | Hawke's Bay |
| Donnelly | don | Northland |

- `--last` selects 1–144 available observations, newest first. Default 1.
  Report the station, source URL, file timestamps in UTC and Pacific/Auckland,
  and retrieval time. The newest index may change.
- One station file, no paging. Check `partial`, `gaps` and `skipped`
  across the whole file even for a single reading. Never fill gaps.
  Fewer than three days of rows or a missing final newline flags a short file.
  A newest timestamp over 90 minutes old is flagged stale. In that case
  current activity is unknown. These are CLI checks.
- [Data policy](https://solartsunami.otago.ac.nz/data/policy.html) applies.
  **Reference only. Do not publish or disseminate quicklook products.**
  Commercial use requires explicit prior agreement. Keep the returned
  acknowledgement. For scientific use acknowledge and contact the team.
  See [source notes](references/source-notes.md) for the full context.

Thanks to C. J. Rodger, A. T. Hendry and the University of Otago Space Physics
Group for developing and maintaining MANA through the MBIE-funded Solar
Tsunami project.

A header without usable readings exits 6. Activity remains unknown.
