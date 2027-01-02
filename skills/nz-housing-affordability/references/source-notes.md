# Source notes

- Owner: Ministry for Cities, Environment, Regions and Transport (the housing website still uses the hud.govt.nz address)
- Pages: https://www.hud.govt.nz/stats-and-insights/local-housing-statistics/about-the-local-housing-statistics-dashboard (`ratio`, `rent-share`) and https://www.hud.govt.nz/stats-and-insights/change-in-housing-affordability-indicators/about-the-indicators (`change`)
- Data licence: CC BY 4.0, https://www.mcert.govt.nz/copyright/, except third-party material
- Outbound host: www.hud.govt.nz, which had no robots.txt (HTTP 404)
- Authentication: none
- Update cadence: Local Housing Statistics monthly, affordability indexes quarterly, rent shares each census
- Last verified: 2026-12-30. For Auckland the ministry's dashboard showed the same figures as the CLI: rent +3.4%, deposit +5.9%, mortgage +4.1%, and 29.8% of renting households paying 40% or more

## Files

Each page links one XLSX of about 2 MB. Its `?m=` value is the SHA-1 of the file, which the CLI checks. Nothing is cached.

| Command | Sheet | Rows |
|---|---|---|
| `ratio` | `Metrics` | theme `Affordability`, series `Timeseries Median-Median ratio` |
| `rent-share` | `Metrics` | theme `Rent Proportion`, the four "equal to or more than" series |
| `change` | `Indices` | the named index with `index_value` and `annual_change` |

## Definitions from the pages

- Median-median ratio: modelled median annual disposable (after-tax) household income compared with the median property sale price.
- Affordability indexes: change in rents, house prices, or the cost of a new mortgage, compared with growth in median disposable household income. The dashboard says a higher index means becoming more affordable.
- The ministry says the indexes track one area over time and can't compare how affordable two areas are.
- Recent income is modelled and gets revised. Rents peak early each year, so compare the same quarter.

## Traps

- **Zero for "no earlier year".** `annual_change` is 0, not blank, in the first year of several series. The CLI returns `null` there. Every other published change equals the index divided by the index a year earlier, minus one. One that does not is left out and named, and if many fail the CLI stops, because the unit would have changed.
- **Zero for "no ratio".** The median-median series holds 0 for 54 council quarters, including Wairoa for March and June 2026. The CLI gives the newest real quarter, or `null` in a history.
- The national house price index has a lone 1.5269 for March 1970, and then starts at 0.0584 in September 1979. The CLI leaves the lone figure out and names it when the period asked for includes it.
- Changes and shares are fractions in the file (0.0341 is 3.41%). The CLI returns percent.
- `Current Median-Median ratio` holds the same figure under the first day of June. The time series is used instead.
- `Metrics` repeats some series as ranks. They are ignored.
- The two files name one council differently: Lower Hutt City and Hutt City. Both names work.
- Chatham Islands has rent shares only.
- On 2026-12-30 the affordability dashboard offered September 2026, but the download ended in June 2026. The CLI warns when the download is old.
- On the same day the Local Housing Statistics page said MBIE was rebuilding its rental bond data, and that the ministry lacked the information to have full confidence in recent weekly rents. The rent index draws on bond data.
