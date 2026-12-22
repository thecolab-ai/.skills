# Source notes

- Primary owner: Ministry for Primary Industries
- Primary source: https://fs.fish.govt.nz/Page.aspx
- Declared outbound hosts: fs.fish.govt.nz, geospatial.mpi.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-22

- **Catch and limits:** Ministry for Primary Industries (MPI) Fisheries Infosite, https://fs.fish.govt.nz. `Page.aspx?pk=6&tk=97` lists 170 species. `Page.aspx?pk=7&sc=SNA&ey=2025` gives one species for the fishing year ending in 2025. The host has no robots.txt (404).
- **Areas and rules:** MPI map services at https://geospatial.mpi.govt.nz, folder `MARINE`. `Quota_Management_Areas` layer 99 holds 677 quota areas. `CommercialFishing` layer 0 holds 735 commercial rules, including closures. Its robots.txt returned HTTP 502, so it states no rules.
- **Licence:** both sites point to MPI's copyright page (https://www.mpi.govt.nz/about-this-site/mpi-copyright/), which is CC BY 4.0 unless stated otherwise, third-party material excepted. It was read from a 6 December 2026 archive copy because the live page blocks scripts. The map layers show only an MPI copyright line. A person should confirm that the site-wide terms cover them before commercial use.

## What the site says about its own data

From https://fs.fish.govt.nz/Page.aspx?pk=138, last updated 12 September 2023:

- Limits are those set at the beginning of the fishing year. In-season and pre-season increases are not included.
- Fishers may carry forward up to 10% of unused entitlement, which can put catch above the limit.
- Catch outside New Zealand waters (stock codes ending ET) is incomplete.
- Foveaux Strait dredge oysters are recorded as numbers of oysters. Scallops are recorded in meat weight.
- GLM9 changed its fishing year in 2024. White warehou WWA5 and WWA6 became WWA5B in 2007. South Island eels moved from ANG to LFE and SFE in October 2016.

## Parser checks

The skill adds up the stocks and compares them with the page's own total, so a dropped row is an error. Limits exist before 2002 but catch does not, so earlier years are refused. The export volume (shown as 0) and take figures (shown as "Unknown") are not returned, because they are not real figures. Some long stock names are shortened with "..." by the site.
