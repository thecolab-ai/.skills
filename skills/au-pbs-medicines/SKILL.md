---
name: au-pbs-medicines
description: "Search Australian PBS medicines by name, then look up a PBS item code for brand listings, maximum quantities, repeats, DPMQ or DPMA and general patient charges in AUD. No individual eligibility, pharmacy quotes or medical advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Pharmaceutical Benefits Scheme"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.pbs.gov.au/search"
  thecolab.allowed_domains: "www.pbs.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian PBS medicine listings

Use Python 3.10+ for personal reference on the [PBS website](https://www.pbs.gov.au/).

```bash
python3 scripts/cli.py search paracetamol --json
python3 scripts/cli.py item 1746X
python3 scripts/cli.py item 10598T --json
python3 scripts/cli.py item 1889K --json
```

Search normalises accents, quotes and dashes. Results give medicine groups,
presentations and PBS codes. A brand search can return a whole medicine group.
Check the brand on each item. Report `meta.skipped_count` and `meta.skipped`
for partial groups, presentations or brands.
A confirmed empty search exits 0. Coverage and prices remain unknown.
Use the exact code, strength, pack size and schedule to distinguish items.
Multiple codes can cover one presentation. A single item lookup shows its
schedule and authority label. Link to the item for full restrictions.

- Report the maximum packs, units and repeats with the listed AUD amounts.
  Whole packs are integers. Fractional packs retain the exact decimal string.
  For an amount-based listing, report `max_amount` with its unit and
  `dpma_aud` (dispensed price for maximum amount). Packs and units are null.
  DPMQ is the base dispensed price for the maximum quantity. Agreed additional
  fees may apply. The general patient charge is the listed maximum for the
  specified quantity. The safety net column is the maximum recordable value.
- Preserve a literal `Nil` for a listed patient charge or safety net.
  Numeric AUD values remain decimal strings, including `0.00`.
- Check `brands` even when `item_prices` is populated. A brand with its own
  prices uses those amounts. Preserve its premium notes without adding the
  premium again. Use the summary only for listed brands without separate
  prices. When the summary is null, use only the individual brand rows.
  Preserve the manufacturer and manner of administration when shown. Do not infer eligibility, actual cost or treatment options.
- The item pages show no effective date. Give the UTC retrieval time and cite
  the page. See [source notes](references/source-notes.md) for coverage.

© Commonwealth of Australia. [PBS copyright](https://www.pbs.gov.au/general/copyright)
permits personal general reference reproduction with copyright and
[disclaimer](https://www.pbs.gov.au/general/disclaimer) notices intact, limited to
one copy for whole-site reproduction. Other rights, including commercial reuse,
are reserved except as permitted under the Copyright Act 1968 (Cth).

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live item.
