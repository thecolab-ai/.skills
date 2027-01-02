---
name: nz-ade-changes
description: "Stats NZ's own notices of changes to tables in Aotearoa Data Explorer (ADE): corrections of errors, revised estimates, new tables, tables that stop, and boundary changes, with the affected table names. Use for 'has Stats NZ corrected or updated the table I downloaded', 'what changed in Aotearoa Data Explorer since March', 'why does my population estimate no longer match', or a table code such as CEN23_MAO_071. Notices from October 2025 onwards. It does not fetch ADE data (that needs a key), and it does not cover news releases (use nz-stats-published-releases)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Stats NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "1h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/large-datasets/aotearoa-data-explorer-changes-by-date/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Aotearoa Data Explorer changes

Read the [Aotearoa Data Explorer changes by date](https://www.stats.govt.nz/large-datasets/aotearoa-data-explorer-changes-by-date/) page of Stats NZ.

```bash
python3 skills/nz-ade-changes/scripts/cli.py changes --json
python3 skills/nz-ade-changes/scripts/cli.py changes --since 2026-04-01 --until 2026-09-30
python3 skills/nz-ade-changes/scripts/cli.py changes --match "correct error"
python3 skills/nz-ade-changes/scripts/cli.py changes --match "population estimates ward"
python3 skills/nz-ade-changes/scripts/cli.py changes --table CEN23_MAO_071
python3 skills/nz-ade-changes/scripts/cli.py changes --limit 3 --brief
```

- With no options, every notice comes back, newest first
- `--match` keeps notices that have all the words anywhere, table names included. A word also matches the start of a longer word, so "correct" finds "corrected"
- `--table` looks for one table code. Many notices give a table's name and no code, so also try `--match` with words from its name
- `--brief` leaves out the lists of tables and gives their number

## Read the results correctly

- Each entry of `parts` is a paragraph with the list that follows it. **Read the paragraph before you say a listed table changed.** Some lists name tables that did *not* change, or that will change later
- `date` is the day of the notice in New Zealand. It is not always the day the data changed
- **No notice does not prove a table is unchanged.** Stats NZ announces some changes here and does not promise to list all of them. Compare the download date with the release page as well
- The words are the publisher's. Do not turn a notice into a verdict on the user's own file

## Limits

- The page starts in October 2025. A `--since` or `--until` before the first notice is marked partial
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests. This is one page, kept for up to one hour in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ

See `references/source-notes.md` for the page layout. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
