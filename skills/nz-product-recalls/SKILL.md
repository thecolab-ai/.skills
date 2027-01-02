---
name: nz-product-recalls
description: "Check whether a consumer product sold in New Zealand has a recall notice (heaters, toys, cots, chargers, appliances, clothing) by product word, brand, supplier, category, hazard or date, using the official Product Safety site's own search over all its notices. Not for food recalls, medicines or medical devices, or most vehicle recalls."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Product Safety New Zealand"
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
  thecolab.source_url: "https://www.productsafety.govt.nz/recalls"
  thecolab.allowed_domains: "www.productsafety.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Product Recalls

Search official Product Safety New Zealand recall notices with a read-only Python CLI.
Searches run on the site itself, so they cover every notice it lists (1,641 on 22 December 2026), not just recent ones.

## Commands

```bash
# list latest recall notices
python3 scripts/cli.py latest --json
# search every notice for a product, brand or other word
python3 scripts/cli.py search "heater" --json
python3 scripts/cli.py search "heater" --category "electric" --from 2020-01-01 --to 2022-12-31 --json
# notices whose supplier section contains the name
python3 scripts/cli.py supplier "TopmaQ" --json
# notices in one of the site's categories
python3 scripts/cli.py category "baby products" --json
# notices whose hazard section contains the words
python3 scripts/cli.py hazard "sunburn" --json
# read one notice by the last part of its web address
python3 scripts/cli.py recall "topmaq-workshop-tripod-electric-infrared-heater-2kw" --json
# always refuses (exit 7): the source has no active/closed field
python3 scripts/cli.py active --json
```

Options:

- `--limit N`: notices returned in full, 1–100 (default 20). Other matches are still listed by title.
- `--max-pages N`: result pages to read, 12 notices each, 1–150 (default 10, so 120 notices).
- `--max-seconds N`: stop starting new requests after this long, 5–900 (default 40).
- `--include-resolved`: also search recalls the site marks as resolved. It leaves these out by default.
- `--from` / `--to`: publication dates as YYYY-MM-DD (New Zealand dates).

Without `--json` the CLI prints readable text.

## Read the coverage before you answer

`query.coverage` says what was checked:

- `site_total`: how many matches the site itself states.
- `listed`, `pages_fetched`, `all_pages_read`: how many of those were read.
- `returned`, `not_returned`: notices given in full, and the title, date and link of the rest.
- `complete`: true only when every match was read and returned in full. Always false for an empty result.
- `words_not_searched`: words the site cannot look up.

**No match does not mean no recall exists.** Say what was searched, and link the official list.
The site matches whole words only: "heater" and "heaters" give different results, so try both, then the brand,
then a more general word. It cannot find codes that mix letters and digits, such as "S2068". A search made only
of such codes exits 7 instead of returning an empty result.

## Interpretation

- Match the notice's own product identifiers (model, batch, dates sold). Do not extend a recall beyond them.
- Keep the remedy wording faithful to the official notice.
- This skill reports notices. It does not judge whether a product is safe, contact suppliers or submit claims.
- Food recalls: `nz-food-recalls`. Medicines and medical devices: `medsafe-recalls-nz`. Vehicles: NZTA's
  recall site at https://www.vehiclerecallsafety.nzta.govt.nz

Text is Crown copyright (MBIE) under CC BY 4.0; photos and logos are not covered
(https://www.productsafety.govt.nz/about-us/copyright). Credit the Ministry of Business, Innovation and Employment.

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/test_contract.py` — contract audit and offline search regression tests
- `scripts/smoke_test.py` — parser fixtures and bounded live probes
- `tests/fixtures/` — trimmed listing, search and notice pages
- `references/source-notes.md` — how the site search behaves, and source limits
