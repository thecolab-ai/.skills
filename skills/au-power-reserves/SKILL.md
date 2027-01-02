---
name: au-power-reserves
description: "Read Australian NEM short-term PASA regional reserve forecasts, demand scenarios and lack of reserve codes in AEMO half-hourly assessments. No outage predictions, official declarations or live emergency alerts."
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/Short_Term_PASA_Reports/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AEMO short-term electricity reserves

Read the latest [NEMWeb Short Term PASA report](https://nemweb.com.au/Reports/Current/Short_Term_PASA_Reports/).
This forecast starts after the near-term pre-dispatch period. It cannot establish current conditions, declared lack of reserve (LOR) events, customer outages or safety.

```bash
python3 skills/au-power-reserves/scripts/cli.py
python3 skills/au-power-reserves/scripts/cli.py --region SA1
python3 skills/au-power-reserves/scripts/cli.py --region NSW1 --day 1 --json
```

- Default output gives the first interval with the lowest forecast regional reserve in each trading day. The LOR code and calculated levels belong to that interval. The daily count covers valid intervals with a nonzero modelled code. Check `valid_intervals_in_day` before quoting either figure. Fewer than 48 means the day is incomplete.
- Use `--day 1` through `--day 6` for all 48 half-hours of a selected forecast day. Each day starts at 04:00 and the first interval ends at 04:30 AEST (UTC+10 all year). Read dates from the output. Use NSW1, QLD1, SA1, TAS1 or VIC1, a state name or its abbreviation. ACT selects the entire NSW1 region, including the ACT.
- Demand figures are the 10%, 50% and 90% probability of exceedance forecasts in MW for the same interval. Keep missing values unknown.
- Keep reserve and calculated LOR1 and LOR2 levels in MW, preserving signed reserve. Report AEMO's code as published. Do not infer a declaration from a threshold or add regional reserves together.
- Add `--json` to any lookup. Include run, issue time, coverage, UTC retrieval time and report link. The rolling ZIP link expires. See [field and coverage notes](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions) allow use for any purpose with accurate attribution of AEMO and its material. Confidential and third-party-owned commissioned reports are excluded. Credit Australian Energy Market Operator, PUBLIC_STPASA report, including for the trimmed fixture.

Report any skipped rows and the resulting gaps. A verified report with no records means coverage is unknown.
