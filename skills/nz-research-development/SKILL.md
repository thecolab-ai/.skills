---
name: nz-research-development
description: "How much New Zealand businesses, government and universities spend on research and development (R&D), from the yearly Stats NZ survey. Use for 'R&D spending in computer services or food manufacturing', 'how many NZ businesses do R&D', 'who funds R&D', 'how many people work in R&D', 'why do firms do R&D', by industry, business size and sector, and 'how does NZ R&D as a share of GDP compare with Australia or the OECD'. Years 2016 to the latest survey. Not grants, tax credits or who received them, not named companies, not regions, not patents."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Stats NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/information-releases/?dateFiltersID=108"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ research and development

Read the yearly [Stats NZ research and development survey](https://www.stats.govt.nz/information-releases/?dateFiltersID=108). The skill finds the newest release itself.

```bash
python3 skills/nz-research-development/scripts/cli.py figures --measure spending --by industry --name "computer services" --json
python3 skills/nz-research-development/scripts/cli.py figures --measure spending --by sector --from 2018
python3 skills/nz-research-development/scripts/cli.py figures --measure businesses --by industry --year 2025
python3 skills/nz-research-development/scripts/cli.py figures --measure staff --by size --year 2024
python3 skills/nz-research-development/scripts/cli.py measures --match "source of funds"
python3 skills/nz-research-development/scripts/cli.py figures --measure 09 --by total --year 2024
python3 skills/nz-research-development/scripts/cli.py gdp-share --name "New Zealand" --sector business
python3 skills/nz-research-development/scripts/cli.py gdp-share --year 2023
```

- `figures` gives one measure `--by` `industry`, `anzsic` (broader standard industries), `group`, `size`, `sector` or `total`
- `--measure` is `spending`, `wages`, `businesses`, `staff` (full-time equivalents), `headcount`, or a code from `measures`
- `measures` lists all of them: funding sources, purposes, types of research, staff, reasons and work with universities
- `gdp-share` gives R&D spending as a percentage of GDP for New Zealand and about 45 other countries and groups
- Years: the last five by default. Use `--year` for one, or `--from` for that year onwards

## Read the results correctly

- **Odd years survey businesses only.** 2025 has no total for New Zealand and no government or university figures. The newest full total is 2024. Do not compare a business figure with an all-sector total
- Null `value` with `marker` `...` means not collected, `..` not available and `C` confidential. None of them is zero
- `relative_sampling_error_percent` is Stats NZ's measure of how rough a figure is. Give it for small industries, where it can be large
- Dollars are millions, exclude GST and are **not** adjusted for inflation. Do not describe a rise as real growth
- `spending` is R&D done inside the organisation. Paying someone else to do it is a separate measure
- `industry` is the grouping used for international comparison. It is not the same as `anzsic`, so do not mix the two
- `revised` marks figures changed since they were first published
- The survey design is comparable from 2018. A warning appears when 2016 is included. There was no 2017 survey
- In `gdp-share`, other countries come from the OECD and can be a year older than labelled. `no_figure_for` names countries with nothing for the years asked

## Limits

- No company names, regions, grants or tax credits
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests, so a first answer takes about 35 seconds. Answers are kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ, and the OECD for other countries

See `references/source-notes.md` for the files. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
