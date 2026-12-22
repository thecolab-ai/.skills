# Source notes

- Primary owner: Ministry for Primary Industries
- Primary source: https://www.canopy.govt.nz/resources-and-insights/
- Declared outbound hosts: www.canopy.govt.nz, www.legislation.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-22

## Area, harvest and exports

Published by the Ministry for Primary Industries (MPI) on Canopy, https://www.canopy.govt.nz/resources-and-insights. robots.txt allows these paths. The site links to MPI's copyright terms: CC BY 4.0 unless stated otherwise, third-party material excepted. File names change with each release, so the skill finds the link on the page every time.

| Command | Page | Period on 22 December 2026 |
|---|---|---|
| `area` | national-exotic-forest-description-report | as at 1 April 2025, yearly |
| `harvest` | wood-processing | year ended 31 March 2026 |
| `exports` | forestry-quarterly-trade-statistics | quarter ended September 2026 |

- **Area:** National Exotic Forest Description tables 10 to 16. For minor species in the 2025 edition, the source's regional totals fall short of its national total by up to 1,100 hectares. The skill shows the figures as published and says how large the gap is.
- **Harvest:** a dash means nil. Auckland was merged into Northland and the Central North Island, so its later figures are returned as missing.
- **Exports:** Stats NZ overseas trade data compiled by MPI. Older quarter headings are spreadsheet dates and a few are misspelt ("Mach 2022"). The skill checks that quarters run in order, and that rows add up to the grand total. Pulp, panels and paper are also in the workbook but are not returned, because some older values are not in the unit the heading states.

## Carbon tables

Climate Change (Forestry) Regulations 2022, SR 2022/266, Schedule 4. Machine-readable XML: https://www.legislation.govt.nz/secondary-legislation/pco-drafted/2022/266/en/latest.xml/. robots.txt disallows only `/items/` and `/*?`. Section 27 of the Copyright Act 1994 says no copyright exists in regulations.

- The site answers networks outside New Zealand with an empty HTTP 202. The skill then uses `references/schedule-4.json`, saved from version 1 July 2026, and says so.
- When the site does answer, the skill checks headings, units, the region key and ages 0 to 50. Any change is an error, not a quiet fallback.
- Tables 1 and 2 are carbon stock. Tables 3 and 4 are residual wood and roots after clearing.
- To refresh the copy: fetch the XML from a New Zealand network, run it through `parse_schedule` in `scripts/cli.py`, and save the result with the new dates.

| Code | Region | Districts, by 1989 boundaries (Schedule 2) |
|---|---|---|
| Ak | Auckland | Auckland, Northland, Hauraki, Thames-Coromandel |
| W/T | Waikato/Taupo | Hamilton, Matamata-Piako, Otorohanga, South Waikato, Taupo, Waikato, Waipa, Waitomo |
| BOP | Bay of Plenty | Kawerau, Opotiki, Rotorua, Tauranga, Western Bay of Plenty, Whakatane |
| Gis | Gisborne | Gisborne |
| H/SNI | Hawke's Bay/Southern North Island | Hawke's Bay, Manawatu-Wanganui, Taranaki, Wellington |
| N/M | Nelson/Marlborough | Marlborough, Nelson, Tasman |
| C/W | Canterbury/West Coast | Canterbury, West Coast, Kaikoura, Chatham Islands |
| O | Otago | Central Otago, Clutha, Dunedin, Queenstown-Lakes, Waitaki |
| S | Southland | Gore, Invercargill, Southland |
