---
name: nz-driver-licence-fees
description: "Look up New Zealand driver licence fees listed by Work and Income for a new learner, restricted or full licence by class, Class 1 re-sits and test rescheduling. No renewals, eligibility decisions, booking or individual quotes."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Ministry of Social Development"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://map.workandincome.govt.nz/map/income-support/extra-help/recoverable-assistance-payment/maximum-amount-payable-01.html"
  thecolab.allowed_domains: "map.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nz Driver Licence Fees

Use Python 3.10+ and network access. Run from this directory.

```bash
python3 scripts/cli.py --class 1
python3 scripts/cli.py --fee new --class 4 --json
python3 scripts/cli.py --fee re-sit --stage learner --class 1
python3 scripts/cli.py --fee reschedule --json
```

The [Work and Income fee schedule](https://map.workandincome.govt.nz/map/income-support/extra-help/recoverable-assistance-payment/maximum-amount-payable-01.html)
covers new licence fees, additional Class 1 tests and a rescheduling row.
The [new licence guide](https://map.workandincome.govt.nz/map/income-support/extra-help/recoverable-assistance-payment/new-driver-licences-01.html)
explains the included tests and when the Class 1 re-sit fee applies.

- Omit filters to read all three tables. Select `--class` 1 through 6 and
  optionally `--fee new`, `--fee resit` or `--fee reschedule`.
  Filter by `--stage learner`, `restricted` or `full`. The all-stage
  rescheduling row matches every stage. Both resit and re-sit work.
  If `meta.partial` is true, report the count and names in `meta.skipped`.
- Preserve the stage and group labels. Each `cost_nzd` is an NZD decimal
  string for the listed fee. Classes sharing a cell share the listed price.
  The source spells the learner re-sit label “Leaner”. Missing rows mean
  no fee is listed for that combination. Never treat a missing price as zero.
- Keep `meta.test_conditions.rules` with the amounts. The guide concerns
  Recoverable Assistance Payments. The published maximum does not establish
  eligibility, actual fees payable, exemptions or rescheduling conditions.
  No renewal, overseas conversion, payment or booking service is included.
- `meta.latest_data` is the schedule page modification date. The test notes
  have separate dates and provenance in `meta.test_conditions`. Neither is
  a fee commencement date. Retrieval times are UTC. Date checks use
  Pacific/Auckland. Totals count table rows before and after filtering.

## Reuse

Credit © Crown, Ministry of Social Development. The [site copyright notice](https://map.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html)
licenses text under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise stated. Logos, marks, images and design are excluded.
The CLI extracts tabular values and groups class numbers. See
[source notes](references/source-notes.md) for limits and fixture attribution.
