---
name: au-generator-availability
description: "Look up daily Australian NEM generator availability offers in MW, recall days, unit state codes and offer dates by dispatchable unit ID (DUID) or region in AEMO medium-term PASA. Excludes real-time generation, confirmed outages and energy limits."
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/MTPASA_DUIDAvailability/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian generator availability

Use Python 3 to fetch one forecast date from the latest [AEMO MT PASA unit report](https://nemweb.com.au/Reports/Current/MTPASA_DUIDAvailability/).

```bash
python3 skills/au-generator-availability/scripts/cli.py --region TAS1
python3 skills/au-generator-availability/scripts/cli.py --duid BW01 --json
python3 skills/au-generator-availability/scripts/cli.py --duid LYA1 --date 2028-01-01
```

- Defaults to all units on the first date in the file. Check the printed coverage before choosing a `--date YYYY-MM-DD`. The example date will eventually roll off.
- Select a DUID or one region (NSW1, QLD1, SA1, TAS1 or VIC1). State names and abbreviations also work. Exact IDs take priority when punctuation varies. The regional result lists individual units. Add `--json` for structured output.
- Give recall time in days when published. A blank means no time was supplied. It cannot establish when a unit will return.
- Quote the date, DUID, MW, published unit state code, latest offer timestamp and carryover status. State the report issue time, retrieval time and source link. Market dates and times use fixed AEST (UTC+10) year round. Retrieval is UTC.
- These offers can be old or carried over and exclude energy limits. Never infer actual generation, outage confirmation, a registration classification or a supply guarantee. Preserve zero MW. Flag partial results and unknown fields. See [field and coverage notes](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions) allow use for any purpose with accurate attribution to AEMO and its material. Confidential documents and third-party-owned commissioned reports are excluded. Credit Australian Energy Market Operator, MT PASA DUID Availability report, including for the trimmed fixture.

A verified report with no records returns an empty list. Coverage remains unknown. Report any skipped rows and missing units. Broken report structure or an unusable selection fails validation.
