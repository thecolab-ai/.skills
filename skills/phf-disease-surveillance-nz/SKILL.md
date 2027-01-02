---
name: phf-disease-surveillance-nz
description: "Look up reported cases of notifiable diseases in New Zealand by year (measles, whooping cough, meningococcal disease, salmonella, tuberculosis and about 40 others), with age, sex, ethnicity and district splits, plus weekly COVID-19 levels in wastewater. Use for disease case counts, rates and trends. Data is yearly, so it cannot say whether there is an outbreak now. Not for flu, COVID-19 case counts, vaccination or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "New Zealand Institute for Public Health and Forensic Science (PHF Science)"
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
  thecolab.source_url: "https://raw.githubusercontent.com/ESR-NZ/Notifiable-Diseases-Annual-Dashboard-/main/data/National_Total.csv"
  thecolab.allowed_domains: "raw.githubusercontent.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Notifiable diseases and COVID-19 in wastewater

Reads the CSV files PHF Science (formerly ESR) publishes on GitHub, using `scripts/cli.py`. Each command makes one request.

```bash
python3 scripts/cli.py diseases
python3 scripts/cli.py cases "whooping cough" --from 2019
python3 scripts/cli.py cases measles --by ethnicity --year 2025
python3 scripts/cli.py cases measles --district northland
python3 scripts/cli.py wastewater --weeks 12
python3 scripts/cli.py wastewater --region auckland --json
```

- `cases` shows every year held (2006 on). With `--by age|sex|ethnicity|district` it shows the newest year unless you give `--year`, `--from` or `--to`.
- Common names such as "whooping cough" and "TB" work. An unclear name such as "hepatitis" is an error that lists the matches.
- Every command takes `--json`.

## Reading the answer

- `case_count` is a **count** of reported cases in a calendar year. `rate_per_100000` is a **rate**. Say which one you are quoting.
- A `null` rate with "suppressed by the source" means too few cases for a reliable rate. Don't work one out.
- Reported cases are not all infections.
- **The disease data is yearly and arrives the following year.** It cannot answer "is there an outbreak now?". Say so, and point to the [PHF Science dashboards](https://www.phfscience.nz/digital-library/notifiable-disease-dashboard/).
- `--by district` uses the former district health board areas.
- Wastewater figures are virus **levels**, not cases or people. `population_covered` is the people living in the sewage areas tested, about 2.3 million nationally.
- Weekly testing stopped in eleven regions in mid-2024. Asking for one gives old figures and a `STALE` warning, which you must repeat.
- COVID-19 variants are left out: the source's "last two weeks" file was last changed in December 2024.
- Not medical advice. For symptoms or vaccination, contact Healthline (0800 611 116) or a GP.

## Terms

CC BY 4.0. The source requires the credit line in `meta.attribution`. It also says you must not suggest PHF Science endorses your use.

`references/source-notes.md` lists files, columns, limits and error codes. Run `scripts/test_contract.py` for the offline checks and `scripts/smoke_test.py` for a live one.
