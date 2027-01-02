---
name: au-organ-donation
description: "Look up monthly and year-to-date Australian deceased organ donation counts by state of donation in the latest ANZOD report. Covers actual donors, transplant recipients and solid organs transplanted by type, excluding living donors and waiting lists."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Australia and New Zealand Organ Donation Registry (ANZOD)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://anzorrg.org.au/reports?registry=anzod&type=monthly+report"
  thecolab.allowed_domains: "anzorrg.org.au,assets.anzorrg.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian deceased organ donation

Run from the skill folder with Python 3.10+ and Adelaide time zone data.
Read the latest [ANZOD monthly report](https://anzorrg.org.au/reports?registry=anzod&type=monthly+report).

```bash
python3 scripts/cli.py --state QLD
python3 scripts/cli.py --month latest --json
python3 scripts/cli.py --month ytd --state Australia --by-organ
```

- Give an Australian state or territory name, abbreviation or Australia for
  the published national figures. Omit the state for all jurisdictions.
  Use `--month YYYY-MM` for one calendar month within this issue. By
  default the output includes each month plus a separate January-to-date
  total. Never add cumulative figures or national totals to their parts.
- Report actual deceased donors, recipients and solid organs transplanted
  as separate counts. An actual donor includes a retrieval begun even
  when no organ could be used. Recipients count once in a month. Paired
  organs count separately and a split liver counts once.
- With `--by-organ`, `organs_by_type` breaks down the same solid organ
  total into kidney, liver, heart, lung, pancreas and stomach/intestine.
  Pancreatic islets are excluded. These counts are already included in
  `organs_transplanted`.
- All three measures use **state of donation**. Victoria includes Albury,
  NSW. Recipient residence, living donation, transplant procedures,
  waiting times and clinical decisions are outside scope.
- Cite the PDF URL, report month, production date, data receipt cutoff and
  UTC retrieval time. Figures can be revised. Include row totals and
  skipped series. Null means unknown. The latest report supersedes earlier
  releases. This lookup gives no running count for the current day.

© ANZORRG. Preserve the [attribution and disclaimer](https://anzorrg.org.au/data-management/attribution-statement)
in `meta.licence` with the full registry name. Describe extraction and follow
its publication and presentation requirements. [Data use conditions](https://anzorrg.org.au/data-management/data-use)
apply to registry data requests. No open licence or commercial reuse grant
was identified for this report. Use for reference only.

[Site robots.txt](https://anzorrg.org.au/robots.txt) and
[asset robots.txt](https://assets.anzorrg.org.au/robots.txt) disallow automated
access to these paths for named bots including GPTBot. The PDF host signals
reference use and no AI training. Check that your use is allowed.
See [source notes](references/source-notes.md).

The register and asset hosts block GPTBot, Google-Extended and PerplexityBot or other named bots in robots.txt. Do not use the report for AI training.
