---
name: tas-service-centres
description: "Find Service Tasmania centres in Tasmania, Australia. Read street addresses, regular opening hours, displayed local changes and Services Australia notes by town. No open-now checks, public holiday calendar or appointments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Service Tasmania"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.service.tas.gov.au/find-a-service-centre"
  thecolab.allowed_domains: "www.service.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Service Tasmania centres

Use the [statewide directory](https://www.service.tas.gov.au/find-a-service-centre) for street addresses, phone, regular hours and displayed local notices. Use the exact town name, ignoring case. Omit the filter to get all towns.

```bash
python3 skills/tas-service-centres/scripts/cli.py --json
python3 skills/tas-service-centres/scripts/cli.py --town Whitemark
python3 skills/tas-service-centres/scripts/cli.py --town Currie --json
```

Include split hours, local notices and their dates in answers. A displayed change can be for a future date. Times are local to Tasmania (Australia/Hobart, AEST or AEDT). The directory's regular hours can be overridden by local exceptions or [public holiday closures](https://www.service.tas.gov.au/public-holidays). Holiday calendars and site-wide banners are outside this lookup. No displayed notice does not confirm normal operation. Never infer whether a centre is open now.

With `--json`, read `results` and `meta` for source, UTC retrieval time, listed and returned counts, paging flag and `latest_data` (when the directory page changed). Individual schedules have no verification date. A missing service note means the entry had none. See [source notes](references/source-notes.md).

© Tasmanian Government. The [copyright notice](https://www.tas.gov.au/codi) permits non-commercial download, printing and reproduction acknowledging the copyright owner and source location. Other uses require permission unless separately authorised.
