# Source notes

- Owner: Ministry for Cities, Environment, Regions and Transport (the housing website still uses the hud.govt.nz address)
- Page: https://www.hud.govt.nz/stats-and-insights/urban-land-dashboard/data-download
- Definitions: https://www.hud.govt.nz/stats-and-insights/urban-land-dashboard/defining-the-indicators-and-their-interpretation and https://www.hud.govt.nz/stats-and-insights/urban-land-dashboard/technical-notes
- Data licence: CC BY 4.0, https://www.mcert.govt.nz/copyright/, except third-party material
- Outbound host: www.hud.govt.nz, which had no robots.txt (HTTP 404)
- Authentication: none
- Update cadence: new-build figures yearly, each dated 30 June; land differences when a council gets new valuations, about every three years
- Last verified: 2026-12-30, against the workbook published 22 May 2026

## File

The page links one XLSX of about 1 MB, whose name changes with each edition. Its `?m=` value is the SHA-1 of the file, which the CLI checks. Nothing is cached. The CLI reads the sheet `Urban land efficiency indicator`; the sheet `Context indicators` (consents, population, rents, interest rates) isn't used, because other skills answer those questions from their own sources.

## Definitions from the technical notes

- **New builds** are dwellings sold within 5 years of the estimated build date, at arm's length, for $50,000 to $10,000,000, with 40 to 2,000 square metres of floor. Sales come from the District Valuation Roll.
- **Construction cost** is the building consent value plus 30%: a 25% cost buffer and 5% for agent fees and other buying costs. Consent values come from Stats NZ.
- **Units** are ownership units, set against consents for townhouses, flats and units.
- **Rural-urban differential** compares modelled land value within 1 km each side of the town edge (2 km for Auckland and Christchurch), after allowing for distance to the centre and water, slope, median income and development cost. The edge is drawn from land zoning by an algorithm and isn't an official boundary.
- `Irregular Period`: valuations weren't three years after the previous ones. `Incomplete data`: more than half the data is from earlier rounds.
- A high ratio in one city doesn't by itself mean land supply is tighter there. The ministry warns about hills, coast and other local limits.

## Traps

- Nelson City apartments, June 2025: the file has a price, a blank cost and a ratio of 0. The CLI returns `null` for a price, cost or ratio of 0.
- Eight published rural-urban differences are below zero (for example Whangārei 2015). They are real: rural land was worth more. Their ratios are below 1.
- Units and apartments are missing for many councils, or stop years ago. The CLI gives the last one with its date and a warning.
- The published ratios are returned as they are. They are not recalculated.
- 66 councils and a national figure have new-build data. Only 24 councils have a rural-urban figure, and there is no national one.
