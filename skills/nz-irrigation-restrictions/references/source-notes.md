# Source notes

- Primary source: https://data.ecan.govt.nz/data/12/Water/Low%20flow%20restrictions/JSON
- Authentication: none
- Last verified: 2026-12-22
- Council contact pages, linked but not fetched: `www.ecan.govt.nz`, `www.hbrc.govt.nz`,
  and pages on the hosts below

## Endpoints and rules

| Council | Source | Used for | Unknown when |
|---|---|---|---|
| Canterbury | `data.ecan.govt.nz/data/12/Water/Low flow restrictions/JSON?SiteNo=` | Percent of allocation allowed per band and day, two years of rows, plus tomorrow from the afternoon | No row dated today (NZ time); empty `data`; percent outside 0 to 100; conflicting rows; negative river flow |
| Canterbury sites | `gis.ecan.govt.nz` Resource_Consents_Active layer 22 | Names, numbers, positions, and whether the site is a river, lake or bore | List cut short or fields changed |
| Hawke's Bay | `data.napier.govt.nz/regional/hbrc/enviro_data/lowflow/table.php`, the frame on the council's Low Flows page; `map.php` for positions | OK or Ban for each trigger flow | Sample older than yesterday or in the future; no trigger; word, colour and flow disagree |
| Horizons | `horizons.govt.nz/environment/water/watermatters/low-flow-restrictions-summary` | Row shading, read through the page's own legend | "No site / data"; flow server missing, older than 6 hours or different from the flow server's latest hour; unbelievable flow; totals do not match |
| Wellington | `gw.govt.nz/your-region/resource-consents/water-takes-and-bores/` | Cut-offs by catchment and take type | Page is for another season; "check each consent"; site under repair; l/s and m3/s figures disagree |
| Gisborne | `www.gdc.govt.nz/environment/rivers,-water-and-wetlands/our-rivers/water-level-low-flows` | A and B block cut-offs for the Waipaoa and Te Arai | Page blocked or reworded; the two statements of a cut-off disagree; previous day's flow incomplete |
| Flow servers | Hilltop: `hilltop.gw.govt.nz`, `hilltopserver.horizons.govt.nz`, `hilltop.gdc.govt.nz` | Measured flow | Newest reading over 6 hours old, in the future, negative or impossible |

- Hilltop times have no offset and are NZ standard time (+12:00) all year. This
  was checked against the clock at all three servers.
- At site 68801, two years of rows for bands 4, 5 and 9 show the percentage
  falling as flow falls, so 100 means the full allocation is available.
- Canterbury's `BandNo` is not the band name: `BandNo` 6 at site 68801 is "Band 5".
  The CLI matches the name.
- Canterbury `AssessedFlow` has no unit in the feed. For bores it is a depth and
  for lakes it is a level.
- Horizons listed 1,059,125 l/s at Makotuku at SH49A, shaded as not restricted.
  Its flow server has no flow for that site.
- Gisborne works out its take status from the previous day's median flow, or the
  mean at tidal sites, after midnight. The status itself is in an embedded
  report that has no open feed.
- Wellington's page links PDF consent lists that name consent holders. The CLI
  does not return those links.

## Network

Horizons' flow server refused a host outside New Zealand and answered from
inside it. Gisborne's page sometimes returns a bot check. The CLI reports these
as `unknown` and does not try to get around them.

## Terms

- Canterbury data: "All data unless specifically stated is licensed under a
  Creative Commons Attribution 4.0 International License"
  (<https://data.ecan.govt.nz/>). `robots.txt` on that host says `Disallow: /`.
  The council's website terms (<https://www.ecan.govt.nz/info/copyright>) allow
  only "personal, informational and non-commercial purposes".
- Hawke's Bay: "personal, informational and non-commercial purposes only"
  (<https://www.hbrc.govt.nz/our-council/about-this-site/copyright-and-privacy/>).
- Horizons: "may be used for personal and business purposes. However, you are
  not permitted to copy or republish any substantial amount"
  (<https://www.horizons.govt.nz/terms-and-conditions/>).
- Wellington: "licensed for re-use under a Creative Commons Attribution 4.0
  International Licence" (<https://www.gw.govt.nz/your-council/legal/>).
- Gisborne: no reuse licence found.

Test fixtures hold trimmed Canterbury and Wellington data. Horizons, Hawke's Bay
and Gisborne tests use made-up sites, because their terms limit copying.
