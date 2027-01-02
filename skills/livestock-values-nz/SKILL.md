---
name: livestock-values-nz
description: "Inland Revenue's livestock values for tax in New Zealand, by class and year since 2012: national average market values (NAMV, herd scheme) and national standard costs (NSC) for sheep, beef cattle, dairy cattle, deer, goats and pigs. Use for: what value does IRD set for a mixed-age ewe, R2 heifer or dairy cow, how has it moved, what is the national standard cost. These are tax values, not sale prices, saleyard results or schedule prices, and this skill gives no tax advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.taxtechnical.ird.govt.nz/determinations/livestock"
  thecolab.allowed_domains: "www.taxtechnical.ird.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Livestock values for tax

Run `scripts/cli.py`. Add `--json` for full records with sources.

```bash
python3 scripts/cli.py values --type sheep                      # latest national average market values
python3 scripts/cli.py values --year 2024 --class "mixed-age ewes"
python3 scripts/cli.py costs --type "dairy cattle"              # latest national standard costs
python3 scripts/cli.py history --class "mixed-age ewes" --from 2020 --to 2026
python3 scripts/cli.py history --class "rising 2 year" --costs --type sheep
```

Farmers write R1 and R2 for "rising one-year" and "rising two-year". Types are sheep, beef cattle, dairy cattle, deer, goats and pigs.

## Always say this

These are tax values set once a year. They are **not sale prices**. Never offer one as what an animal is worth today, what a saleyard paid, or what a meat company will pay. Inland Revenue says its market values may not match a region, and are for herd-scheme tax valuation only.

## Two different measures

- `values`: national average market value per head at 30 April, usually published in late May.
- `costs`: national standard cost, an average cost of breeding and rearing, usually published in January to March. Each figure covers one year of growth, and the rising two-year cost is added to the rising one-year cost.

Do not mix or compare them. `determination_year` 2026 applies to `income_year` 2025-26.

- Keep the `livestock` type and breed `group` with every value. "Rising two-year heifers" appears under both beef and dairy.
- Breed groups changed in 2015. Before that, Friesian and Jersey cattle, and red deer and wapiti, had separate values.
- `PARTIAL` in the notes means a year had no matching figure, or a class is listed without one.
- Which valuation scheme to use is a question for an accountant.

Terms: New Zealand secondary legislation carries no copyright. See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.
