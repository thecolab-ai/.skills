---
name: au-services-trade
description: "Look up Australian services exports or imports with New Zealand and other partners in AUD millions by calendar year, country or country group and service, including travel and transport. ABS balance of payments data, excluding merchandise trade."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/international-trade/international-trade-supplementary-information-calendar-year/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australia's international trade in services

Use [ABS International Trade, Supplementary Information, Calendar Year](https://www.abs.gov.au/statistics/economy/international-trade/international-trade-supplementary-information-calendar-year/latest-release)
for Australian exports (Table 5, credits) or imports (Table 6, debits)
of services by trading partner. For goods use au-merchandise-trade.

```bash
python3 scripts/cli.py exports --country "New Zealand"
python3 scripts/cli.py imports --country "New Zealand" --year 2024 --service travel --json
```

- Choose `exports` or `imports` from Australia's perspective. The default
  is the latest published calendar year. Use `--year` for one year from
  2000 onward within that release.
- Both filters match part of a published label, ignoring case. Omit
  filters to see all partners and services. Check the full names returned.
  For overall services use `--service "Services Credits"` for exports or
  `--service "Services Debits"` for imports.
- Preserve signs and units. These are AUD millions at current prices on
  a balance of payments basis. Debits normally appear negative. Use the
  published totals because groups overlap and cells can be perturbed or
  rounded. A zero can mean nil or rounded to zero. `np` (JSON null with
  marker `np`) means unavailable for publication. Never infer those values.
- Keep the sheet footnotes with the answer, including the transport
  debits methodology change. Cite the workbook URL, calendar year,
  Canberra release date and UTC retrieval time. Flag releases over 400
  days old and give skipped rows and counts for partial results.
- Exit codes are 2 for invalid input or no match, 3 for missing time zone
  data, 4 for blocks or rate limits, 5 for outages and 6 for unverifiable data.

© Commonwealth of Australia, Australian Bureau of Statistics. [ABS copyright
and Creative Commons terms](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
apply CC BY 4.0 with exclusions including third-party content, logos and
the Commonwealth Coat of Arms. Figures are selected and reformatted.
See [source notes](references/source-notes.md).
