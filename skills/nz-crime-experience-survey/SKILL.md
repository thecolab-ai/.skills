---
name: nz-crime-experience-survey
description: "What New Zealanders told Stats NZ's 2023 General Social Survey about crime: the share who experienced crime in the last 12 months, how much fear of crime affects their lives, worry about burglary, car theft, card fraud or assault, how safe they feel walking alone at night, and how much they trust the Police. For the whole country or by region, age, gender, ethnicity, household income, disability and other groups, with margins of error. Use for 'what percentage of Aucklanders experienced crime', 'do women feel safe walking after dark' or 'how much do Māori trust Police'. Survey answers collected May 2023 to April 2024, not recorded crime. For offences reported to Police, burglary counts or trends use nz-police-data. No suburb, city or police station figures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.source_url: "https://www.stats.govt.nz/information-releases/wellbeing-statistics-2023/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Crime experience, fear and trust in Police (survey)

Run from this folder. With no options it gives every measure for New Zealand as a whole.

```bash
python3 scripts/cli.py figures --json
python3 scripts/cli.py figures --topic crime --by region
python3 scripts/cli.py figures --topic police-trust --group Māori --group Auckland --json
python3 scripts/cli.py figures --topic safety --by gender
python3 scripts/cli.py groups
```

Each command takes about 12 seconds, because the site's robots.txt asks for ten seconds between requests.

| Topic | What it holds |
|---|---|
| `crime` | % who experienced any crime in the last 12 months |
| `fear` | effect of fear of crime on life, 0 (none) to 10 (large), by band and as a mean |
| `worries` | % very or fairly worried about six specific things |
| `safety` | % who feel very safe or safe in four situations |
| `police-trust` | trust in Police, 0 (none) to 10 (complete), by band and as a mean |

## Reading the answer

- Say it is a survey from May 2023 to April 2024. It is the newest General Social Survey release found on 30 December 2026.
- Give `estimate` with `margin_95` and its `unit`. A band such as "9 to 10" is a percentage of people. "Mean rating" is a score out of 10, never a percentage.
- When two groups' ranges overlap, do not say one is higher.
- Pass on `reliability` when `flag` is `*`, `**` or `***`. A null `estimate` can mean suppressed or not applicable. Give the reason in `reliability`.
- `--group` takes a published name (`groups` lists them) and an unknown one is an error. Some regions are combined, such as Gisborne/Hawkes Bay. "Disabled" returns two official definitions, so name the `breakdown`.
- If `meta.partial` is true, say which figures in `meta.skipped` could not be read.

Quote `meta.release_page` or the download in `meta.source_url`, and credit Stats NZ ([CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/)).

Exit codes: 2 bad input, 4 blocked, 5 source down, 6 the page or file changed. Details are in [source notes](references/source-notes.md).
