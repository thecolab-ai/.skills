---
name: nz-kiwisaver-members
description: "Look up New Zealand KiwiSaver membership counts by age band and total from Inland Revenue for a month or 30 June snapshot. Includes active and provisional members. Excludes new enrolments, contribution amounts and individual account details."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/joining/member-demographics/number-and-age-of-kiwisaver-members"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# KiwiSaver members by age

Read [Inland Revenue membership statistics](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/joining/member-demographics/number-and-age-of-kiwisaver-members).
Run from this directory. The default is the latest month.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --month 2026-06 --json
python3 scripts/cli.py --year 2015 --json
python3 scripts/cli.py --year latest
```

- Use `--month YYYY-MM` for the rolling monthly window or `--year YYYY`
  for a 30 June snapshot from 2012. Quote the selected NZ period
  (`meta.period`), age band in years and count of members. These are
  snapshots. Never sum them across months or years.
- Membership includes active and provisional members. Preserve IRD's
  notes on provisional enrolment, revisions and reporting changes.
  Membership alone does not establish that someone is contributing.
- **Before 2016** the printed 55–64 count includes members aged 65+
  (`combined_with_65_plus`). No separate count is available for that group.
  The unknown-age row is part of the published total (`is_total`).
- Report the returned and total row counts. If partial, name the skipped
  rows and leave their values unknown. Never reconstruct missing counts.
  Cite IRD, the workbook link, its latest period (`meta.latest_data`)
  and the UTC retrieval time. No precise publication time is given.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
for offline checks or `scripts/smoke_test.py` for a live check with Python.

Fixtures and results adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit derogatory or misleading use.
Branding, imagery and third-party material are excluded.
