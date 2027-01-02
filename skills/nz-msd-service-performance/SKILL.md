---
name: nz-msd-service-performance
description: "How fast and how accurately New Zealand's Ministry of Social Development (MSD, Work and Income, StudyLink) processes benefits, from its newest annual report: average working days from first contact to first benefit payment, share of benefit, NZ Super, student loan and student allowance assessments done accurately or within five days, client satisfaction, overpayment debt, public housing register timeliness, and about 100 other published measures with the standard, the result and the year before. National yearly results. Not how long one person will wait, not benefit numbers (use msd-benefits-nz), not rates or eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Social Development"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "7d"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/corporate/annual-report/index.html"
  thecolab.allowed_domains: "www.msd.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MSD service performance

Published results for how well the Ministry of Social Development delivers its services, from the newest
[MSD annual report](https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/corporate/annual-report/index.html).

```bash
python3 skills/nz-msd-service-performance/scripts/cli.py kpis --json
python3 skills/nz-msd-service-performance/scripts/cli.py kpis --query "time to receive" --json
python3 skills/nz-msd-service-performance/scripts/cli.py measures --query "within five working days" --json
python3 skills/nz-msd-service-performance/scripts/cli.py measures --query "student loan"
```

- `kpis`: MSD's key performance indicators. Three years, with results for all clients, Māori and Pacific
  clients where published.
- `measures`: the measures tied to MSD's funding. The standard, the result and the year before.

`--query` needs every word to be in the measure or its heading. Use the report's words: "benefit entitlement",
"entitlements to older people" (NZ Super), "Student Allowance", "card", "Public Housing Register",
"satisfaction", "fraud". Each command downloads a 3 MB PDF and takes about 20 seconds.

## Reading the answer

- **These are national results for a past year.** Do not tell someone their application will take this long.
- **Clocks differ.** The first-payment KPI counts from first contact and includes time the client takes to send
  information. "Within five working days" starts only once MSD has everything. Give the definition with the
  number: it is in `measures` for a KPI and in `notes` for a measure.
- `actual` is the result for `year`. `previous_actual` is the year before, or "new measure".
- Read `measure` and `standard` together: "...will be no less than" + "95%".
- Figures are text exactly as printed, with their %, $ or unit. A score with no unit is explained in the
  measure or its notes.
- This skill does not say whether a standard was met. The report's own status is a picture that is not read.
- `described_in_words: true` is a KPI without figures. Follow its `url`, which opens the page.

Only the newest report is read. Older ones are linked from `index_url`. For people on a benefit use
`msd-benefits-nz`, and for grants and cancellations use `nz-msd-benefit-flows`.

## Terms

[CC BY 4.0](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html). Credit the
Ministry of Social Development and give the page link in `url`.

Pages, checks and traps: `references/source-notes.md`. Code: `scripts/cli.py`, with `scripts/pdf_text.py`.
