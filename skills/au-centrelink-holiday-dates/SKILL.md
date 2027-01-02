---
name: au-centrelink-holiday-dates
description: "Look up published Australian Centrelink public holiday reporting and payment date changes by normal date for allowances, pensions and listed family payments. Includes Farm Household Allowance. No personal account, eligibility or payment prediction."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Services Australia"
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/public-holiday-reporting-and-payment-dates"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Centrelink public holiday dates

Fetch [Services Australia's four holiday tables](https://www.servicesaustralia.gov.au/public-holiday-reporting-and-payment-dates) for the published period. Read-only, with one request per invocation. Leave at least 10 seconds between requests.

```sh
python3 skills/au-centrelink-holiday-dates/scripts/cli.py --json
python3 skills/au-centrelink-holiday-dates/scripts/cli.py --group pension --reporting no
```

- `--group allowances` and `--group pension` follow the page headings. Check `meta.payments` for the payment names Services Australia places in each group. The pension section also covers listed family payments.
- `--reporting yes` selects “If you have to report”. It gives the normal and new reporting dates, revised payment date and next payment date.
- `--reporting no` selects “If you don’t have to report”. It gives the normal, revised and next payment dates.
- For a single row, specify both filters and add `--normal-date YYYY-MM-DD`. With reporting, supply the normal **reporting** date. Without reporting, supply the normal **payment** date. An unlisted date means the change is unknown. Never infer that payment is unchanged.

These are Australian calendar dates as printed, without times or zone conversion. `latest_data` is the page update date. `retrieved_at` is UTC. `listed` counts all four tables' rows before filtering. The page may cover a past holiday. Keep years and reporting conditions with the dates. No account access, personal determination, prediction or advice.

[Services Australia © Commonwealth of Australia](https://www.servicesaustralia.gov.au/copyright), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated. Dates are reformatted. See [source notes](references/source-notes.md) for exclusions and [site notices](https://www.servicesaustralia.gov.au/site-notices) for limits on general information.
