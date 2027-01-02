---
name: nz-refugee-resettlement
description: "Count refugees arriving and settling in New Zealand each year to June since 2015-16, from Immigration New Zealand. Gives quota refugees settled in each of 13 places such as Christchurch, Nelson or Invercargill, and arrivals by nationality through the refugee quota, family support and community sponsorship. Use for how many refugees settled in my city last year, or how many came from Syria. Not for asylum claims or appeals, visa rules or how to apply, support services, other migrants, refugees who later moved, or nationality by place."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Immigration New Zealand"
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
  thecolab.source_url: "https://figure.nz/table/XkEVpFM8QOIbtEqe"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Refugee resettlement in New Zealand

Refugees by where they were settled and by nationality, for years ended June since 2015-16. Read with `scripts/cli.py`.

```bash
python3 scripts/cli.py settlement
python3 scripts/cli.py settlement --place Christchurch --year all
python3 scripts/cli.py arrivals
python3 scripts/cli.py arrivals --nationality Syria --year 2020-2026
python3 scripts/cli.py arrivals --route family --nationality total --year all
python3 scripts/cli.py arrivals --route sponsored --year 2024/25 --json
```

- `--place`: Auckland, Waikato, Manawatu, Masterton, Levin, Wellington, Nelson, Blenheim, Christchurch, Ashburton, Timaru, Dunedin or
  Invercargill. `total` gives the country.
- `--route`: `quota` (default), `family` (Refugee Family Support Category) or `sponsored` (community sponsorship, since 2022-23).
- `--year`: `latest` (default), `all`, `2025/26`, `2026` or `2016-2026`. A single year means the June it ends in.
- Every command takes `--json`.

## Reading the answer

- **Settlement covers quota refugees only.** People who came through family support or sponsorship are not in the place figures.
- **Places are the source's own.** Most are single towns or cities; Waikato and Manawatu are wider names. It has no figure for a place
  that is not on the list.
- **A blank nationality is not a zero.** The source hides a nationality with fewer than five people and counts any in `Other`. The
  `note` says so, or says that none were counted when the others already add up to the total. A nationality with fewer than five in
  every year is usually not named.
- Congo and D.R. of Congo are separate rows.
- The source does not say which nationalities went to which place, so the skill cannot either.
- Asylum claims, approvals and appeals are not covered.

## Source and terms

Immigration New Zealand data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link, edition,
release date and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the offline
checks and `scripts/smoke_test.py` for a live one.
