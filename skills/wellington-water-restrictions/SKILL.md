---
name: wellington-water-restrictions
description: "Look up current residential water restriction levels in metropolitan Wellington, New Zealand. Returns Tiaki Wai’s sprinkler, hose and garden watering rules for Wellington City, Porirua, Lower Hutt and Upper Hutt. Excludes Kāpiti, Wairarapa, farm water takes and water outages."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Tiaki Wai"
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
  thecolab.source_url: "https://www.tiakiwai.co.nz/water-networks/topic/drinking-water/water-conservation/water-restrictions"
  thecolab.allowed_domains: "www.tiakiwai.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington Water Restrictions

Fetch the four metropolitan councils in one request. Run from this skill's directory.

```bash
python3 scripts/cli.py current --json
python3 scripts/cli.py current --city "Upper Hutt"
python3 scripts/cli.py current --city Porirua --json
```

- `--city` accepts Wellington, Porirua, Lower Hutt or Upper Hutt, ignoring case.
  Lower Hutt is listed as Hutt City Council. The two Hutt councils have separate cards.
- Report the displayed `level` (0–4), `summary` and `rules` together. Keep the published
  exceptions and times in New Zealand local time (Pacific/Auckland, NZST or NZDT).
  Level 0 has no detail panel and returns null rules. Do not infer a watering day
  from an address or apply these rules outside the selected council.
- The [current cards](https://www.tiakiwai.co.nz/water-networks/topic/drinking-water/water-conservation/water-restrictions)
  give no effective date or update time. Freshness is unknown. Quote the UTC
  retrieval time and source link. Official notices and bylaws take precedence.

## Access and reuse

[Tiaki Wai terms](https://www.tiakiwai.co.nz/about-us/who-we-are/terms-and-conditions)
allow personal, informational or non-commercial use. Commercial use requires
permission. Reproduce accurately, acknowledge the source and copyright (© Tiaki Wai)
when sharing, and obtain separate permission for third-party material.
[robots.txt](https://www.tiakiwai.co.nz/robots.txt) disallows automated access to
this path for named crawlers and specifies `ai-train=no,use=reference`. Check that
your use is allowed.

See [source notes](references/source-notes.md) for parsing, errors and tests.
