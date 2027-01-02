# Source notes

- Owner: Ministry for Cities, Environment, Regions and Transport (the housing website still uses the hud.govt.nz address)
- Page: https://www.hud.govt.nz/funding-and-support/accessing-sustaining-tenancies
- Data licence: CC BY 4.0, https://www.mcert.govt.nz/copyright/, except third-party material
- Outbound host: www.hud.govt.nz, which had no robots.txt (HTTP 404)
- Authentication: none
- Update cadence: when providers change; the page was last changed on 2026-01-23
- Last verified: 2026-12-30, 49 entries, 11 regional headings

## How the page is read

- The list is the accordion with the id `find-sustaining-tenancies-support-services`. Each `details` holds one `h3` regional heading and a paragraph per entry.
- A paragraph is `Provider - place, place`. The hyphen has a no-break space on one side in many of them. A paragraph without that form is skipped, named in `meta.skipped`, and the answer is marked partial.
- `meta.latest_data` is `dateModified` from the page's JSON-LD block.
- A provider can appear under several regions, once for each contract area.
- "Wellington Central", "West Auckland" and "Southland" are the page's own place names. Nothing on the page says which suburbs they include.

## Not used

The `/changes` RSS feed of this page stopped in August 2022.
