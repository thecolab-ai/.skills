---
name: tas-fishing-licences
description: "Look up Tasmania, Australia recreational fishing licence fees for inland angling, one or two rods, juniors, whitebait, or sea fishing gear. Includes concession exclusions and licence periods. No purchases, eligibility decisions or season openings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Tasmanian Inland Fisheries Service and Fishing Tasmania"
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
  thecolab.source_url: "https://www.ifs.tas.gov.au/the-rules/angling-licence"
  thecolab.allowed_domains: "www.ifs.tas.gov.au,fishing.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian recreational fishing licence fees

Use `inland` for the [Inland Fisheries Service angling schedule](https://www.ifs.tas.gov.au/the-rules/angling-licence)
or `sea` for [Fishing Tasmania recreational sea fishing licences](https://fishing.tas.gov.au/recreational-fishing/recreational-sea-fishing-licences).
Each request returns one complete schedule.

```bash
python3 skills/tas-fishing-licences/scripts/cli.py inland
python3 skills/tas-fishing-licences/scripts/cli.py sea --json
```

- Report fees in AUD and give the licence year (`latest_data` to
  `licence_year_end`) in Tasmania local dates (AEST/AEDT), source URL,
  UTC retrieval time, relevant conditions and any warning. The dates
  describe the price schedule. Individual validity and fishing seasons vary.
- Keep one and two rod prices separate from the second rod amendment
  fees. Distinguish full-season, five-season, short-term, junior,
  replacement and whitebait rows. Preserve “No Fee” where printed.
- For sea licences preserve gear and age notes, exceptions and both the
  additional type charge at initial purchase and the later addition fee.
  Report each schedule's concession exclusions from `meta.conditions`
  and the fee category. Do not combine costs or decide eligibility.
- No applications, live closures, permission checks or purchasing.

© Tasmanian Government. The [copyright notice](https://www.tas.gov.au/codi)
permits downloading, printing and reproduction for non-commercial purposes
with credit to the owner and source location. Other uses require permission
unless specifically authorised.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixtures and live checks.
`scripts/provenance.py` formats results.
