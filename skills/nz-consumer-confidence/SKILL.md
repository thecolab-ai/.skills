---
name: nz-consumer-confidence
description: "Get New Zealand's latest consumer confidence readings from the OECD: the quarterly national survey figure and the monthly OECD-harmonised index, with earlier periods for comparison. Use for 'how confident are New Zealand consumers' or 'is consumer confidence up or down'. Does not cover business confidence, inflation expectations, retail spending, other countries, or the separate monthly ANZ-Roy Morgan figure."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "OECD"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CS,/NZL.Q.CCICP.PB._Z.Y._Z._Z.N"
  thecolab.allowed_domains: "sdmx.oecd.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand consumer confidence

Reads two New Zealand series from the [OECD data service](https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CS,/NZL.Q.CCICP.PB._Z.Y._Z._Z.N?lastNObservations=8&format=csvfilewithlabels).
Run from this directory. Python 3.10 or later, no key.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --series national-quarterly --periods 12 --json
python3 scripts/cli.py --series harmonised-monthly --periods 6
```

| Series | What it is |
|---|---|
| `national-quarterly` | The national survey figure as the OECD receives it, seasonally adjusted |
| `harmonised-monthly` | The OECD's index, adjusted so countries can be compared. Its latest period may differ. |

- Always name the series and the period with a figure. For "the latest", check both latest periods and report them separately.
- Never compare or average the two series. Each has its own scale.
- A quarterly figure of 91.4 does not mean that 91.4% of people are confident. The source calls the unit a percentage
  balance and gives no neutral level, so do not state one.
- To say up or down, compare two periods of one series and quote both figures.
- `status` is the source's remark on a figure, such as provisional. It is `null` for ordinary figures.
- If `meta.partial` is true, `meta.warnings` names the series or period that is missing.
- Quote the series' `source_url` and `meta.retrieved_at` (UTC). OECD gives periods, not publication dates.

`--periods` takes 1 to 200. Exit codes: 2 bad input, 4 blocked, 5 source unavailable, 6 format changed. More in
[source notes](references/source-notes.md).

OECD's [terms, section 3](https://www.oecd.org/en/about/terms-conditions.html), allow copying and reuse of data, also
commercially, unless a third party's limits apply. Credit the OECD with the dataset name, link and retrieval date.
The service limits how many requests one address may send, so do not call it in a loop.
