---
name: nz-ird-uomi
description: "Look up New Zealand Inland Revenue use of money interest (UOMI) rates on underpaid and overpaid tax. Retrieve IRD’s published rate changes or the row for a past NZ date. No interest calculation, penalty assessment or tax advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.ird.govt.nz/managing-my-tax/penalties-and-interest/interest-on-overpayments-and-underpayments"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Inland Revenue use of money interest

Read [IRD's rate table](https://www.ird.govt.nz/managing-my-tax/penalties-and-interest/interest-on-overpayments-and-underpayments)
with `scripts/cli.py`. Without a date it returns every published change,
newest first. For a New Zealand calendar date it returns the row with the
most recent start on or before that date.

```bash
python3 skills/nz-ird-uomi/scripts/cli.py
python3 skills/nz-ird-uomi/scripts/cli.py --on 2025-05-07 --json
python3 skills/nz-ird-uomi/scripts/cli.py --on 2025-05-08 --json
```

- Quote both annual percentages with their effective start. IRD charges
  interest on underpayments and pays interest on overpayments. The table
  alone does not establish whether interest applies to an account.
- Dates use Pacific/Auckland. `meta.latest_data` is the page's last update.
  Always relay `meta.warning` if present. Changes after the update are
  unverified. Retrieval is in UTC.
- One page, no paging. `published` counts all start dates and `returned`
  counts selected rows. Future dates and dates before coverage fail.
  See [source notes](references/source-notes.md) for the checks.

The fixture and output adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accurate reproduction, acknowledgement and non-misleading,
non-derogatory use. Branding, imagery and third-party rights are excluded.
