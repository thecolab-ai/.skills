---
name: au-electricity
description: "Get Australia's latest five-minute National Electricity Market wholesale electricity spot price and demand by region from AEMO. Use for NSW, Queensland, South Australia, Tasmania and Victoria, including negative spot prices. Excludes retail tariffs, WA and NT."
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/DispatchIS_Reports/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian NEM dispatch

Use Python 3.10+ and the standard library. Read all five regions first or pass
a single region ID (NSW1, QLD1, SA1, TAS1 or VIC1, case insensitive).

```bash
python3 skills/au-electricity/scripts/cli.py
python3 skills/au-electricity/scripts/cli.py --region NSW1 --json
```

Quote the interval, region, units and price status with the figures. Link to the
AEMO report in the output. The [NEMWeb dispatch directory](https://nemweb.com.au/Reports/Current/DispatchIS_Reports/)
is a rolling list, so individual report links expire.

Report RRP in AUD/MWh and total demand in MW. The interval ends in AEST
(UTC+10 all year). Preserve negative prices, suspension flags and price
status. Treat stale, incomplete and intervention errors as unknown. See
[report fields and coverage](references/source-notes.md) for time and data checks.

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow any purpose with accurate attribution of AEMO and its material. This
excludes confidential or third-party-owned commissioned reports. Credit the
Australian Energy Market Operator, NEMWeb PUBLIC_DISPATCHIS report, including
for the trimmed 23 December 2026 20:25 AEST fixture (columns and unrelated
rows removed, footer count adjusted). AEMO [does not support web scraping](https://tech-specs.docs.public.aemo.com.au/Content/TSP_EMMS_9December2025/9Dec2025.pdf).
Use for bounded lookups.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
lookup with Python 3 from this skill directory. `scripts/provenance.py` formats
the JSON envelope.
