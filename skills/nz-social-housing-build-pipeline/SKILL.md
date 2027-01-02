---
name: nz-social-housing-build-pipeline
description: "How many new government-funded social homes in each New Zealand region are approved, finished (delivered) or expected, from the housing ministry's monthly Budget 2024 and Budget 2025 delivery dashboard, with earlier months back to September 2025. Can also give the Māori housing programme on the same dashboard. Use for 'how many new social homes are being built in Auckland', 'how many have been delivered in Hawke's Bay' or 'social housing pipeline by region'. Not Kāinga Ora's own building or existing state houses, the housing waiting list, named projects or addresses, private building consents, or how to get a house."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "housing"
  thecolab.source_owner: "Ministry for Cities, Environment, Regions and Transport"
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
  thecolab.source_url: "https://www.hud.govt.nz/sitemap.xml"
  thecolab.allowed_domains: "www.hud.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Social Housing Build Pipeline

Regional figures from the monthly housing delivery dashboard, a one-page PDF.

## Commands

```bash
# Newest figures for all 14 regions, or some of them
python3 skills/nz-social-housing-build-pipeline/scripts/cli.py homes --json
python3 skills/nz-social-housing-build-pipeline/scripts/cli.py homes --region Auckland --region Wellington --json
# Compare months (up to 6)
python3 skills/nz-social-housing-build-pipeline/scripts/cli.py homes --region "Hawke's Bay" --month 2026-01 --month 2026-11 --json
# Social and Māori housing programmes together
python3 skills/nz-social-housing-build-pipeline/scripts/cli.py homes --region Northland --programme social --programme maori --json
# Which months have a dashboard (takes about 30 seconds)
python3 skills/nz-social-housing-build-pipeline/scripts/cli.py editions --json
```

Regions are the dashboard's own: Northland, Auckland, Waikato, Bay of Plenty, East Coast, Hawke's Bay, Taranaki, Manawatū/Whanganui, Wellington, Tasman/Nelson/Marlborough, West Coast, Canterbury, Otago and Southland. It has no towns or addresses.

## Reading the answers

- `delivered` homes are finished and available for tenants. `approved` homes have funding but **are not finished yet**.
- `expected` is approved, delivered and proposed homes together. **It can change**, because proposals are still being assessed. Don't call it a promise, and don't add it to the other two.
- **This is not all social housing.** It covers homes funded by Budget 2024 and Budget 2025 and run by community housing providers. Kāinga Ora's building and older programmes are left out. Say so when someone asks about "all" social homes.
- 0 is a real, published 0: that region has no homes in this programme.
- Give the month or `as_at` date. The Māori housing data is usually a month older than the social housing data.
- `meta.dashboards` has the dashboard's own national figures. Pass on warnings that say the source's totals don't add up, or that start `STALE` or `INCOMPLETE`.

With `--json`, errors are JSON on stdout. Exit codes: 2 invalid or unknown input, 4 blocked, 5 source unavailable, 6 source format changed.

## Terms

[CC BY 4.0](https://www.mcert.govt.nz/copyright/), except third-party material. Credit the Ministry for Cities, Environment, Regions and Transport.

## Resources

- `scripts/cli.py` - commands; `scripts/dashboard.py` - regional blocks; `scripts/pdf_text.py` - PDF words; `scripts/periods.py` - months; `scripts/core.py` - fetching, errors and output; `scripts/provenance.py` - result envelope
- `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` - definitions, how the PDF is read, traps
