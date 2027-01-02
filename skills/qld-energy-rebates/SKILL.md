---
name: qld-energy-rebates
description: "Read Queensland, Australia household electricity and reticulated natural gas rebate amounts per year, GST notes and card restrictions. No eligibility decisions, applications, daily billing rates or LPG."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Queensland Government"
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
  thecolab.source_url: "https://www.qld.gov.au/community/cost-of-living-support/concessions/energy-concessions/electricity-gas-rebates"
  thecolab.allowed_domains: "www.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland household energy rebates

Read the [Queensland Government household page](https://www.qld.gov.au/community/cost-of-living-support/concessions/energy-concessions/electricity-gas-rebates)
with Python 3. Both commands return both annual rates.

```bash
python3 skills/qld-energy-rebates/scripts/cli.py
python3 skills/qld-energy-rebates/scripts/cli.py --json
```

- Report the annual AUD amounts including GST, the billing note, page
  update date in Queensland (AEST), source and UTC retrieval time.
- Keep the joint eligibility text with the amounts. Preserve exclusions,
  electricity-only qualifications, the Health Care Card footnote and
  metered consumption and household rules. Do not extend electricity
  rules to gas. Reticulated natural gas excludes bottled LPG.
- No eligibility ruling, application, daily proration or separate
  operator billing rates. No personal details required.
  [Coverage and freshness](references/source-notes.md).

© The State of Queensland 2026. Source Queensland Government. Its
[copyright notice](https://www.qld.gov.au/legal/copyright) permits reuse
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise noted. Exceptions include logos, coat of arms, trademarks
and third-party rights. The fixture and results excerpt and reformat text.
