---
name: nz-gaming-machine-proceeds
description: "Look up how much money is lost on pokies (gaming machines) in New Zealand pubs, clubs and TABs each quarter, and how many venues and machines are licensed, from Department of Internal Affairs figures. Covers districts, regions, 20 of Auckland's 21 local boards, and the country, since March 2015. Use for how much was spent on pokies in Porirua last quarter, or how many pokie machines Rotorua has. Not for casinos, Lotto, online or sports betting, a named venue's takings, grants paid from pokie profits, or problem gambling help."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Department of Internal Affairs"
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
  thecolab.source_url: "https://figure.nz/table/CEjIc6u8kRue3lQY"
  thecolab.allowed_domains: "figure.nz,www.dia.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gaming machine proceeds in New Zealand

Money lost on pokies outside casinos, with licensed venues and machines, each quarter since March 2015. Read with `scripts/cli.py`.

```bash
python3 scripts/cli.py area
python3 scripts/cli.py area --district Porirua
python3 scripts/cli.py area --district Rotorua --year 2025
python3 scripts/cli.py area --district Albert-Eden --year all --quarter mar
python3 scripts/cli.py area --region Canterbury
python3 scripts/cli.py area --district all --json
```

- `--district` takes a district, a city or an Auckland local board. `Auckland` adds up the 20 local boards the source
  has; it has no row for Great Barrier (Aotea).
- `--year`: `latest` (default, the newest quarter), `all`, `2025` or `2015-2026`. A year returns each of its quarters.
- `--quarter`: `mar`, `jun`, `sep` or `dec`, the month the quarter ends in.
- `--json` gives machine-readable output.

## Reading the answer

- **Check the date.** Figure.NZ can be two or more quarters behind the department. The skill warns when the newest quarter is over
  200 days old. The department's own page, https://www.dia.govt.nz/gambling-statistics-gmp-dashboard, often has a newer national
  figure, but not one for each district in its text. The skill does not read that page.
- `proceeds_nzd` is what players lost in the three months to `quarter_ended`: money put in, less money paid out. It is not
  adjusted for inflation, and it is not what they put in.
- `venues` and `machines` are those licensed on the last day of the quarter. Don't add them across quarters.
- National, regional and Auckland figures are added up from the source's rows, and their `note` says so.
- **Some districts have no figures of their own.** Kaikōura has been counted with Hurunui since June 2019, Stratford was counted
  with South Taranaki in March 2021, and Central Hawke's Bay with Hastings in December 2024. The Chatham Islands have had no row since September 2024.
  These come back empty with a note, never as zero.
- Casinos, Lotto, the TAB's betting and online gambling are not included.

## Source and terms

Department of Internal Affairs data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link,
edition, release date and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between
requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the offline
checks and `scripts/smoke_test.py` for a live one.
