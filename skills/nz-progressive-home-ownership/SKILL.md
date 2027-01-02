---
name: nz-progressive-home-ownership
description: "Which government-supported rent-to-buy, shared ownership (shared equity) and leasehold providers have delivered homes in New Zealand, where, and how many homes are contracted and settled. Covers the Progressive Home Ownership fund by provider, plus the Kāinga Ora First Home Partner totals and whether each still takes applications. Use for 'rent to buy providers in Hamilton', 'has Habitat for Humanity settled homes in Nelson' or 'is First Home Partner still open'. Not homes for sale now, eligibility decisions, mortgage or repayment sums, First Home Loans, KiwiSaver withdrawals or private rent-to-own offers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "housing"
  thecolab.source_owner: "Ministry for Cities, Environment, Regions and Transport"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.hud.govt.nz/our-work/progressive-home-ownership-fund"
  thecolab.allowed_domains: "www.hud.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Progressive Home Ownership

The Progressive Home Ownership (PHO) fund lent money to approved providers, who help households buy through rent-to-buy, shared ownership or leasehold. The housing ministry's page lists each provider with its places and homes contracted and settled.

## Commands

```bash
# All providers
python3 skills/nz-progressive-home-ownership/scripts/cli.py providers --json
# By place, scheme or name; filters combine
python3 skills/nz-progressive-home-ownership/scripts/cli.py providers --area Hamilton --json
python3 skills/nz-progressive-home-ownership/scripts/cli.py providers --scheme shared-ownership --json
python3 skills/nz-progressive-home-ownership/scripts/cli.py providers --provider Habitat --json
# Totals for Kāinga Ora's separate First Home Partner scheme
python3 skills/nz-progressive-home-ownership/scripts/cli.py first-home-partner --json
```

`--scheme` is `rent-to-buy`, `shared-ownership` or `leasehold`.

## Reading the answers

- The page counts homes **contracted** under the fund and homes **settled**, without defining either further. Neither means a home is available now.
- **A provider's counts cover all its places together.** Never give the whole number to one town.
- With `--area`, always check `meta.not_matched`. The page often lists suburbs, so a provider in Mangere or Flat Bush isn't matched by "Auckland".
- A provider listed "Across New Zealand" comes back for every place.
- `homes_settled: 0` is published. `null` means the page didn't give a usable number.
- `meta.fund_statement` is the page's own sentence about the fund being closed. Pass it on to anyone hoping to apply. Whether one provider still takes households is for that provider to say.
- Give the date in `meta.latest_data` with any count.

With `--json`, errors are JSON on stdout. Exit codes: 2 invalid or unknown input, 4 blocked, 5 source unavailable, 6 page format changed.

## Terms

[CC BY 4.0](https://www.mcert.govt.nz/copyright/), except third-party material. Credit the Ministry for Cities, Environment, Regions and Transport and link the page.

## Resources

- `scripts/cli.py` - commands; `scripts/core.py` - fetching, errors and output; `scripts/provenance.py` - result envelope
- `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` - how the page is read
