---
name: nz-sustaining-tenancies
description: "Find which organisations provide Sustaining Tenancies support in a New Zealand town or region: government-funded help for tenants in private rentals or public housing who are at risk of losing their home. Use for 'who can help me keep my rental in Porirua', 'I might be evicted, who supports tenants in Hamilton' or 'which areas does LinkPeople cover'. Returns the housing ministry's published providers and places, and how tenants get referred. No phone numbers, eligibility decisions, vacancies, legal advice, emergency housing or rent money."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "social-services"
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
  thecolab.source_url: "https://www.hud.govt.nz/funding-and-support/accessing-sustaining-tenancies"
  thecolab.allowed_domains: "www.hud.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Sustaining Tenancies

Sustaining Tenancies helps tenants who are at risk of losing the place they rent. The housing ministry publishes which organisations deliver it and the places each one covers.

## Commands

```bash
# Providers that name a town, city or part of Auckland
python3 skills/nz-sustaining-tenancies/scripts/cli.py providers --area Porirua --json
# Everything under one of the page's regional headings
python3 skills/nz-sustaining-tenancies/scripts/cli.py providers --region Waikato --json
# Where one organisation delivers the service
python3 skills/nz-sustaining-tenancies/scripts/cli.py providers --provider LinkPeople --json
# Regional headings and the places named under each
python3 skills/nz-sustaining-tenancies/scripts/cli.py regions --json
# Who it is for and how tenants reach it, in the ministry's words
python3 skills/nz-sustaining-tenancies/scripts/cli.py access --json
```

Filters can be combined. Case, macrons and a trailing "City" or "District" don't matter.

## Reading the answers

- `service_areas` are the places the ministry lists for that provider. `published_text` is the line as published.
- `meta.latest_data` is the day the ministry last changed the page. Give it, because providers can change without the page changing.
- **No result for a town is not proof that nobody covers it.** The page names main towns, not every suburb. Try the nearest town or the region, and say that you did.
- A warning about more entries under a regional heading means other providers there didn't name the town asked for.
- The page has no phone numbers, addresses, opening hours or waiting times. For contact details use `nz-family-services`, or the provider's own website.
- `access` says tenants can refer themselves. Don't go further and say someone qualifies or will get a place.
- If `meta.partial` is true, some lines couldn't be read. `meta.skipped` holds them.

With `--json`, errors are JSON on stdout. Exit codes: 2 invalid or unknown input, 4 blocked, 5 source unavailable, 6 page format changed.

## Terms

[CC BY 4.0](https://www.mcert.govt.nz/copyright/), except third-party material. Credit the Ministry for Cities, Environment, Regions and Transport and link the page.

## Resources

- `scripts/cli.py` - commands; `scripts/core.py` - fetching, errors and output; `scripts/provenance.py` - result envelope
- `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` - how the page is read
