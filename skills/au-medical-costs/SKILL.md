---
name: au-medical-costs
description: "Look up Australian Medical Costs Finder historical typical provider fees, out-of-pocket costs and no-gap or bulk-billing percentages nationally and by state for a service ID. No current prices, quotes, MBS schedule rates or individual medical or insurance advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Australian Government Department of Health, Disability and Ageing"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://medicalcostsfinder.health.gov.au/"
  thecolab.allowed_domains: "medicalcostsfinder.health.gov.au,www.health.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Medical Costs Finder

Use the service ID from the `id` parameter in a [Finder result](https://medicalcostsfinder.health.gov.au/search/).
Run in this directory. Examples include Q104 for an initial specialist
appointment, Q3 for a short GP consult, H40 for knee replacement and H9
for colonoscopy. An ID is specific to the Finder. An MBS number alone
does not identify the service.

```bash
python3 scripts/cli.py Q104
python3 scripts/cli.py H40 --json
```

Report the service, care setting, financial year, area, publication source,
UTC retrieval time and both medians in AUD. **Both dollar figures are
for cases with an out-of-pocket cost.** The percentage describes the
wider group. When available, `meta.national_out_of_pocket_aud` gives
the national patient payment percentiles (`p10` and `p90`). They describe
the distribution among paying cases. Neither is a minimum, maximum
or state estimate. These are historical, rounded figures. No current price,
individual quote, diagnosis, rebate or eligibility decision.

- In hospital, the percentage is the no-gap share among privately insured
  private hospital cases. Costs cover professional services. Hospital
  charges such as excess and co-payments are excluded.
- Outside hospital, the percentage is the bulk-billed share. These are
  Medicare claims without admission, across reporting providers.

One response covers Australia and the state and territory table.
Use `meta.partial`, `unknown` and `skipped` to identify incomplete rows.
A null amount or missing jurisdiction is unknown. Never fill gaps with
national figures, infer a zero, add medians or subtract one from another.
Report totals. A verified absent service returns empty results and exit 0.
Exit 2 means invalid input,
4 blocked, 5 network failure and 6 unverifiable data.

© Commonwealth of Australia. [Copyright](https://www.health.gov.au/using-our-websites/copyright)
permits unaltered personal or internal reproduction with copyright and
all disclaimers retained. No commercial use. See the [terms](https://medicalcostsfinder.health.gov.au/terms-of-use/),
[Finder disclaimer](https://medicalcostsfinder.health.gov.au/disclaimer/),
[department disclaimer](https://www.health.gov.au/using-our-websites/disclaimer)
and [source notes](references/source-notes.md).

The department’s robots.txt applies to www.health.gov.au, a different host from the Medical Costs Finder API.
