---
name: nz-medicinal-cannabis-supply
description: "How many packs of medicinal cannabis (CBD, THC or combined products) were supplied in New Zealand each month since 2017, from supplier reports to Medsafe published by the Ministry of Health. Use for medicinal cannabis volumes, whether CBD or THC supply is growing, and month or year comparisons. Counts unapproved products supplied under section 29 only. Does not give patient, prescription or dose numbers, prices, product names, approved medicines such as Sativex, licence holders, or advice on getting or using medicinal cannabis."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Ministry of Health"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.health.govt.nz/regulation-legislation/medicinal-cannabis/information-for-industry/data-on-the-supply-of-unapproved-medicinal-cannabis-products"
  thecolab.allowed_domains: "www.health.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ medicinal cannabis supply

Reads the Ministry of Health's
[supply data page](https://www.health.govt.nz/regulation-legislation/medicinal-cannabis/information-for-industry/data-on-the-supply-of-unapproved-medicinal-cannabis-products).

```bash
python3 skills/nz-medicinal-cannabis-supply/scripts/cli.py latest --json
python3 skills/nz-medicinal-cannabis-supply/scripts/cli.py months --start 2025-01 --end 2025-12 --json
python3 skills/nz-medicinal-cannabis-supply/scripts/cli.py months --product thc --start 2026-01 --json
```

- `--product` is `cbd`, `thc` or `both` (products with both as active ingredients). Leave it out for all three,
  which do not overlap. `months` with no dates returns everything from January 2017.
- Always give the month. `latest_data` is the last day of the newest month with a figure. The page is updated
  quarterly and runs at least two months behind, so the newest month is never last month.
- `packs: null` is not zero. `source_cell` says whether the source shows a `dash` or a `blank` (not yet published).
- Packs say nothing about prescriptions, patients or doses. The Ministry states this, so do not estimate them.
- Say that the figures cover unapproved products under section 29 only. Approved medicines and section 25
  named-patient imports are left out, and earlier months can change.
- If `partial` is true, name what is in `skipped_records`. If `stale` is present, say the series is old.

Exit codes: 2 bad question, 4 blocked, 5 site down, 6 page changed.

Ministry content is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified
([copyright page](https://www.health.govt.nz/about-this-site/copyright)). Credit the Ministry of Health.
See [source notes](references/source-notes.md).
