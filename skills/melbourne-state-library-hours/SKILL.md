---
name: melbourne-state-library-hours
description: "Read State Library Victoria opening hours and temporary closures in Melbourne, Australia. Includes public holiday exceptions, exhibition and cafe hours and Heritage Collections Reading Room notices for research or study. Does not determine whether a room is open now."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "State Library Victoria"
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
  thecolab.source_url: "https://www.slv.vic.gov.au/visit/opening-hours"
  thecolab.allowed_domains: "www.slv.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# State Library Victoria opening hours

Read the Melbourne library's opening hours, notices and exceptions together.

```bash
python3 skills/melbourne-state-library-hours/scripts/cli.py
python3 skills/melbourne-state-library-hours/scripts/cli.py --json
```

- If `meta.partial` is true, report `meta.skipped_count` and `meta.skipped`.
  Treat the affected hours or exceptions as unknown.
- Check `meta.announcements`, main holiday exceptions and temporary closures
  alongside the relevant service. A missing announcement leaves other
  closures unknown. Quote conflicting notices together.
- State the service and Melbourne local time (AEST or AEDT). The main library,
  reading rooms, cafes and individual spaces can have different hours.
  Collection request cutoffs are separate from room hours.
- Keep seasonal notices as published. The page gives no visible update date.
  Never infer a missing year, an unspecified closing time or whether a room
  is open now. Give the UTC retrieval time and [opening hours page](https://www.slv.vic.gov.au/visit/opening-hours).
  See [source notes](references/source-notes.md).

## Restricted use

Credit State Library Victoria in full. Its [copyright notice](https://www.slv.vic.gov.au/copyright)
permits unaltered content for education, non-commercial research or study
with acknowledgement. Unauthorised commercial publication and reproduction
are prohibited. Third-party rights can apply. The fixture uses sample notices
and the observed page structure.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixtures
and one live page. `scripts/provenance.py` formats results.
