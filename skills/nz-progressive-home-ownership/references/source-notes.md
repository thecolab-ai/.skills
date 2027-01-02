# Source notes

- Owner: Ministry for Cities, Environment, Regions and Transport (the housing website still uses the hud.govt.nz address)
- Page: https://www.hud.govt.nz/our-work/progressive-home-ownership-fund
- Data licence: CC BY 4.0, https://www.mcert.govt.nz/copyright/, except third-party material
- Outbound host: www.hud.govt.nz, which had no robots.txt (HTTP 404)
- Authentication: none
- Update cadence: not stated; figures are dated on the page
- Last verified: 2026-12-30, 23 providers, figures as at 30 November 2026

## How the page is read

- Providers follow the h2 that starts "Progressive home ownership is already helping". Each h3 is a provider, and the list after it has four labelled lines: `PHO scheme`, `Total number of homes contracted`, `Number of homes settled` and `Location`.
- `meta.latest_data` is the "as at" date above the providers. `meta.page_changed` is the page's own modification date.
- A figure that isn't a number becomes `null` and is named in a warning. A heading without a list goes to `meta.skipped`.
- First Home Partner has its own section and totals. It is a Kāinga Ora scheme, so it is never mixed with the providers.

## Traps

- Counts cover all of a provider's places together. Ka Uruora lists 13 places for 93 contracted homes.
- Places are as typed: regions, towns and suburbs are mixed, some without macrons. New Zealand Housing Foundation lists Flat Bush, Mangere and Panmure but not Auckland.
- One provider's place is "Across New Zealand". It is returned for every `--area`.
- One scheme is typed "Rent to Own". `--scheme rent-to-buy` includes it.
- The fund closed to new funding applications on 30 June 2024, but the counts still change as homes settle.
