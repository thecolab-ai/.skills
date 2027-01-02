---
name: au-rooftop-solar
description: "Fetch Australian rooftop solar generation estimates in MW for the five National Electricity Market regions. Use for the latest or a recent half-hour of distributed PV output from AEMO. Excludes utility solar, installation counts, forecasts, WA and NT."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld,sa,tas"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Energy Market Operator (AEMO)"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/ROOFTOP_PV/ACTUAL/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Rooftop solar generation in the National Electricity Market

Use Python 3 to read a half-hour interval from the
[AEMO rooftop PV measurement reports](https://nemweb.com.au/Reports/Current/ROOFTOP_PV/ACTUAL/).

```bash
python3 skills/au-rooftop-solar/scripts/cli.py
python3 skills/au-rooftop-solar/scripts/cli.py --region NSW1 --json
```

- Defaults to the latest reported interval and all five NEM regions.
  Use NSW1 (including ACT), QLD1, SA1, TAS1 or VIC1.
- For a recent interval add `--end YYYY-MM-DDTHH:MM` with minutes 00 or 30
  in AEST (UTC+10 all year). The listing typically holds two weeks.
- Quote the region, interval end (`meta.latest_data`), estimated rooftop
  generation in megawatts and AEMO quality indicator (`qi`). This is power
  at interval end. Do not describe it as energy produced over the period.
  Report timestamps on filenames run half an hour later. Retrieval is UTC.
- Use only the MEASUREMENT series. Do not sum alternative estimates such
  as SATELLITE with it. [Source notes](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Rooftop PV Actual Measurement,
including the trimmed listing and noon AEST report from 23 December 2026.
