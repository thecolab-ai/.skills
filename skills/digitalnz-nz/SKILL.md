---
name: digitalnz-nz
description: "Search New Zealand's historic newspapers (Papers Past), old photos, museum objects, books, film and radio records in one go through DigitalNZ, and check whether each item may be reused. Use for questions such as what did the papers say about women getting the vote in 1893, find old photos of Tangiwai I can reuse, or is Goodnight Kiwi on NZ On Screen. Returns descriptions, dates, rights and links, plus rough newspaper text where reuse is allowed; it does not download images. DigitalNZ's default terms are non-commercial. Not for library loans or today's news."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "DigitalNZ, National Library of New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://digitalnz.org/"
  thecolab.allowed_domains: "api.digitalnz.org,digitalnz.org,paperspast.natlib.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DigitalNZ

About 37 million records from some 240 organisations: Papers Past newspapers (26 million articles), Te Papa, Auckland Museum, Archives New Zealand, NZ On Screen, RNZ and many local museums and libraries. No key needed.

## CLI

```bash
python3 skills/digitalnz-nz/scripts/cli.py newspapers '"womens franchise"' --year 1893 --limit 5 --json
python3 skills/digitalnz-nz/scripts/cli.py newspapers suffrage --paper "Evening Post" --sort oldest --json
python3 skills/digitalnz-nz/scripts/cli.py search tangiwai --category Images --usage share --json
python3 skills/digitalnz-nz/scripts/cli.py search "goodnight kiwi" --partner "NZ On Screen" --json
python3 skills/digitalnz-nz/scripts/cli.py get 10377952 --fulltext --json
python3 skills/digitalnz-nz/scripts/cli.py facets suffrage --by decade --newspapers --json
```

- `search TEXT` - every collection. Filters: `--collection`, `--partner` (holder), `--category`, `--year` or `--from`/`--to`, `--usage share|modify|commercial`, `--include-overseas`.
- `newspapers TEXT` - Papers Past only. Filters: `--paper`, `--year` or `--from`/`--to`, `--usage`.
- `get ID [--fulltext]` - one record, with the scanned text when the item may be shared.
- `facets [TEXT] --by decade|year|collection|partner|category|usage|paper` - totals for a search, and the names the filters accept.

`search` and `newspapers` also take `--sort oldest`, `--limit` (1 to 100) and `--page` (1 to 100). All commands take `--json`. Put double quotes inside the text for an exact phrase. Misspelt collection, partner, category and paper names are errors.

## Rules for using the results

- **Show each item's rights.** Give `usage` and `rights` with every item. `Unknown` or `not stated` is not permission.
- **Name the holder and link to the item.** DigitalNZ's terms require both: use `holder` and `source_link` (or `link`, the same page directly).
- **The descriptions are for non-commercial use.** See Terms. Tell anyone planning commercial use.
- **Take care with taonga, tūpuna portraits and whakapapa.** DigitalNZ does not mark cultural conditions. Send people to the holder's page. Do not download images.
- **Quote newspapers from the page image.** The text was read by a machine and has errors.
- **No result is not proof.** This index of Papers Past is mostly 1860-1920, thins out to 1949 and has nothing later. Papers Past itself may have more.
- Do not use this to compile records about a private person.

## Terms

[DigitalNZ API terms](https://digitalnz.org/about/terms-of-use/developer-api-terms-of-use), read 22 December 2026:

- Use without a key is allowed. The default terms are **non-commercial** and cover the descriptions only, not the items. Commercial use needs DigitalNZ's separate commercial terms and a key.
- Do not store results for more than 30 days.
- Everyone without a key shares **10,000 calls a day**. When it runs out, the CLI exits 4. Keep searches narrow.

## Resources

- CLI: `scripts/cli.py`; output helper: `scripts/provenance.py`
- Endpoint and field notes: `references/source-notes.md`
