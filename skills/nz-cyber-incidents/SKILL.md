---
name: nz-cyber-incidents
description: "How many cyber security incidents, scams, phishing, ransomware and online fraud cases New Zealanders reported to the National Cyber Security Centre (NCSC, formerly CERT NZ) each quarter, and how much money they lost: totals, direct financial loss, and breakdowns by type, age group, business sector, individuals or organisations, and size of loss, from Quarter 2 2024 on. Use for 'how many scams last quarter in NZ' or 'how much did over-65s lose to cyber crime'. Reported incidents only. Not police crime counts, bank fraud totals or current alerts (use nz-ncsc-alerts)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "National Cyber Security Centre (NCSC), Government Communications Security Bureau"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ncsc.govt.nz/insights-and-research/insights-reports/"
  thecolab.allowed_domains: "www.ncsc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Reported cyber incidents and losses (NZ)

Quarterly figures from the National Cyber Security Centre's
[Cyber Security Insights reports](https://www.ncsc.govt.nz/insights-and-research/insights-reports/).

```bash
python3 skills/nz-cyber-incidents/scripts/cli.py summary --json
python3 skills/nz-cyber-incidents/scripts/cli.py history --json
python3 skills/nz-cyber-incidents/scripts/cli.py breakdown category --json
python3 skills/nz-cyber-incidents/scripts/cli.py breakdown loss-by-age --quarter 2026-Q2 --json
python3 skills/nz-cyber-incidents/scripts/cli.py quarters
```

- `summary`: one quarter's incidents, money lost, who handled them and how many had each type of loss.
- `history`: incidents and money lost for each of the last eight quarters.
- `breakdown`: one quarter by `category`, `individuals`, `organisations`, `sector`, `age`, `loss-by-age`,
  `loss-size` or, up to Quarter 2 2025, `scam-type`.
- `quarters`: the reports there are. Tables can be read from Quarter 2 2024.

Quarters are calendar quarters: `2026-Q3` is 1 July to 30 September 2026. The default is the newest report.

## Reading the answer

- **These are reports to the NCSC, not all cyber crime or scams in New Zealand.** Many go unreported or are
  reported to a bank, Netsafe or the Police instead.
- **The parts do not add to the total.** From 2025-Q2, breakdowns leave out incidents needing specialist support, and ages and
  sectors cover only those who gave them. Read `about` and `total_incidents_in_quarter` before giving a share.
- For a trend use `history`. It has earlier quarters as restated in the newest report, which can differ from
  what `summary --quarter` shows from the report of the time.
- Money is in New Zealand dollars as printed and rounded by the NCSC: "$5.9M" is about 5.9 million.
- "<10" and "<$10,000" are hidden small numbers. Do not turn them into 0. `reports: null` comes with
  `as_published`.
- `partial: true` means some rows could not be read. `meta.warnings` also says where a report disagrees with itself.

A table a quarter does not have, or a report before Quarter 2 2024, is refused (exit 7) with what there is. For
the alerts themselves use `nz-ncsc-alerts`.

## Terms

[CC BY 4.0](https://www.ncsc.govt.nz/legal-privacy-and-copyright/), except logos, emblems, trademarks, design, imagery and third-party material. Credit the NCSC and
link the report in `source_url`.

Source details, checks and traps: `references/source-notes.md`. Code: `scripts/cli.py`.
