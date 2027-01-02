---
name: waikato-water-restrictions
description: "Look up Waikato Waters water restrictions in New Zealand. Which towns are listed at each alert level, when was the map updated and what sprinkler hours, pool rules and commercial restrictions are published? Excludes Hamilton City and Waikato District IAWAI supplies and drinking water safety notices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Waikato Waters"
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
  thecolab.source_url: "https://www.waikatowaters.co.nz/en/our-water/find-my-alert-level"
  thecolab.allowed_domains: "www.waikatowaters.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# Waikato Waters restrictions

Run from the skill folder. Each command reads the public [alert map and guidance](https://www.waikatowaters.co.nz/en/our-water/find-my-alert-level) once.

```bash
python3 scripts/cli.py alerts --json
python3 scripts/cli.py alerts --place Ohaupo
```

- Give the map date (`meta.latest_data`), named places and level with the published restrictions and permitted activities. Times are local to New Zealand (Pacific/Auckland). Retrieval is UTC.
- The unfiltered command gives all places in the **map text**, grouped by level. `--place` matches one full name, ignoring case and macrons. A missing place means unknown (exit 2). The map does not establish an address's supplier.
- This covers Waikato Waters only. [Smart Water](https://www.smartwater.org.nz/alert-levels) lists separate IAWAI information for Hamilton City and Waikato District. These are water-use restrictions, separate from boil water notices.
- Keep the wording and any qualifications. Do not decide what an individual may do. If the date is over seven days old, report the dated snapshot and say present restrictions are unknown.
- Some cloud servers receive HTTP 429. Use a New Zealand home connection where possible. Stop on rate limits and respect `error.retry_after`.

## Terms and checks

[Waikato Waters terms](https://www.waikatowaters.co.nz/en/terms-of-use) allow personal, informational or non-commercial use unless otherwise stated. No commercial permission is assumed. The MIT licence covers code only.

See [source notes](references/source-notes.md) for parsing and scope. Run `scripts/test_contract.py` for offline checks or `scripts/smoke_test.py` for fixtures and one live probe. `scripts/provenance.py` supplies the JSON envelope.
