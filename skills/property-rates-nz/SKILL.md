---
name: property-rates-nz
description: "Look up a New Zealand property's council valuation (CV, RV, capital value, land value) and, where published, its annual rates, from a street address. Covers Auckland, most Canterbury councils (including Christchurch, Selwyn and Timaru), New Plymouth, Stratford, South Taranaki, Dunedin and Lower Hutt. Auckland property IDs also return current annual rates, floor area and land use. Doesn't cover Wellington, Hamilton, Tauranga or other councils, sale price estimates, or owner and ratepayer names."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,canterbury,taranaki,otago,wellington"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "New Zealand councils"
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
  thecolab.source_url: "https://experience.aucklandcouncil.govt.nz/nextapi/property"
  thecolab.allowed_domains: "experience.aucklandcouncil.govt.nz,www.aucklandcouncil.govt.nz,services.arcgis.com,services1.arcgis.com,services2.arcgis.com,gis.ecan.govt.nz,apps.dunedin.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Property Rates NZ

Council valuations and rates for a property, from an address or an Auckland property ID.

## Commands

```bash
python3 skills/property-rates-nz/scripts/cli.py rates --address "84 Liardet Street, New Plymouth" --json
python3 skills/property-rates-nz/scripts/cli.py rates 12344153300 --json
python3 skills/property-rates-nz/scripts/cli.py councils --json
```

- `rates --address "TEXT" [--json]`: valuation at an address in a covered council.
- `rates PROPERTY_ID [--json]`: Auckland only. Current valuation, annual rates, floor area and land use.
- `councils [--json]`: which councils are covered, what each gives, its terms and its limits.

`--address` needs the `nz-place` skill installed beside this one, because address lookup lives there.
For live Auckland rates, run `--address` first and pass the `property_id` it returns to `rates`.

## What each council gives

| Council | Values | Rates | Reuse terms |
|---|---|---|---|
| Auckland | 2024 and 2021 capital and land value, snapshot from June 2025 | by property ID only | none stated |
| Canterbury (10 councils) | capital, land, improvements; each row has its own date | no | none stated on the layer |
| New Plymouth | capital, land | total, with its year | CC BY 4.0 |
| Stratford, South Taranaki | capital, land | total, district, regional | CC BY 4.0 |
| Dunedin | one rating valuation | total, with its year | none stated |
| Lower Hutt | current and past capital and land | current and past | public rates register; no reuse licence stated |

Where no terms are stated, check with the council before republishing or using the data commercially.
Canterbury covers Ashburton, Christchurch, Hurunui, Kaikōura (land value only), Mackenzie, Selwyn, Timaru, Waimakariri,
Waimate and part of Waitaki. Any other council is an error that lists the covered ones, not an empty answer.

## Reading the answer

`lookup_status` is `found` when a value was found for that address. Otherwise:

- `several_addresses`: ask which one is meant, then run again with the full address. Nothing is chosen for you.
- `only_part_of_number`: LINZ lists only a unit, letter or range at that number, such as 2/63 for 63. No value is given.
  Ask whether that is the one meant.
- `results` can hold several rating units at one point, such as flats. All are listed.
- `different_address`: the council lists that land only under another address, for example a neighbouring flat, or one number of a range such as 63-65. Don't
  give that value as the answer. `address_check` shows this row by row.
- `unconfirmed_address`: the council's row has no address, or one that can be read two ways ("12 - 16 Union Street" may be flat 12 at
  number 16, or numbers 12 to 16), or its road name can't be told from another ("Main Road" and "Main Road South"). Confirm it before giving the value.
- A value listed in `zero_in_source` was 0 in the source. That can mean exempt or not loaded, so report it as unknown.
- `found_without_values` and `no_rating_unit` mean unknown, not zero. The status is about valuations: a row can still give rates, so
  check its `address_check` before using them.
- Always give the valuation or record date. A council valuation is not a market price; use `homes-nz` for estimates.
- An Auckland land area of 1 m² is a placeholder. Use `linz-data-service features primary-parcels` for the real area.
- Owner names, ratepayer names, account balances and council legal descriptions are never requested for addresses.

## Notes

- The Auckland property ID route uses the public token in the council's own search page, and that site blocks many
  overseas hosts (HTTP 406). The address route needs no token.
- Layer addresses, columns and traps: `references/api-notes.md`
- Code: `scripts/cli.py`, `scripts/councils.py`. Tests: `scripts/test_contract.py` (offline), `scripts/smoke_test.py` (live)
