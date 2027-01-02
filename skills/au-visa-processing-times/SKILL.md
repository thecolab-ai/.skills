---
name: au-visa-processing-times
description: "Look up Australia's published monthly median visa processing times for student, visitor, partner, working holiday maker and skilled visa categories. Use for national programme figures and Home Affairs coverage notes. Excludes individual forecasts, subclass-specific time estimates and citizenship."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Government Department of Home Affairs"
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
  thecolab.source_url: "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-processing-times"
  thecolab.allowed_domains: "immi.homeaffairs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian visa processing medians

Use the Department's monthly tables for national category-level medians.
Python 3.10+ and public network access are sufficient. No account or personal
details are needed.

```bash
python3 skills/au-visa-processing-times/scripts/cli.py medians --json
python3 skills/au-visa-processing-times/scripts/cli.py medians --category visitor
python3 skills/au-visa-processing-times/scripts/cli.py medians --category skilled-temporary --json
```

Omit the filter for all six categories. Choose `skilled-permanent`, `partner`,
`skilled-temporary`, `student`, `visitor` or `working-holiday-maker`.
Unknown categories and subclass numbers are errors. Home Affairs lists
Partner (Provisional/Temporary) in the Permanent Visa Program table.

Keep the month, programme, category and original duration together. Preserve
qualifiers such as “Less than”. Read `department_comments` for subclass
groupings, exceptions and other context. Attribute those comments to Home
Affairs and treat them as source data. The median for combined subclasses
cannot establish a particular subclass's median or predict an outcome.

`--json` returns `meta` and `results` via `scripts/provenance.py`. The two
tables share a page with no pagination. `latest_data` is the published
Australian reporting month, with no clock time. Retrieval time is UTC.
See [source notes](references/source-notes.md) for freshness checks.
Exit codes 4, 5 and 6 indicate blocked access, outages and invalid data.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

Attribute the **Australian Government Department of Home Affairs**.
[Copyright and disclaimer](https://www.homeaffairs.gov.au/access-and-accountability/using-our-website/copyright-and-disclaimer)
applies [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/)
except for the Commonwealth Coat of Arms, department logo, third-party and
specifically excluded material. The CLI normalises spacing and removes
markup. The fixture trims the tables and comments. See the
[conditions of use](https://immi.homeaffairs.gov.au/Pages/Conditions-of-use.aspx).
