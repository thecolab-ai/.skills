# Source notes

- Primary owner: Toitū Te Whenua Land Information New Zealand
- Primary source: https://www.linz.govt.nz/products-services/data/types-linz-data/sea-level-data/tide-constituents
- Data file: the ZIP linked from that page. On 30 December 2026 it was "NZ Tide Constituents 2025", 54,104 bytes, 56 text files. Its address changes, so the skill reads the link each time.
- Data licence: CC BY 4.0 unless otherwise specified, https://www.linz.govt.nz/copyright
- Declared outbound hosts: www.linz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30
- Updates: LINZ says major ports are updated annually and other locations normally every 3 years, for sites with at least 3 years of data. Some files cover only two years.

## Station files

Each file has six heading lines, then one row per constituent: number, name, frequency (cycles per hour), station, period, amplitude A and phase G.

- Units come from "Units in CM". A file without those words is left out and named.
- Latitude and longitude are degrees and minutes run together: 3651 is 36°51' south. The skill gives decimal degrees, good to about one minute (under 2 km).
- NELSON says latitude 1416, which is not in New Zealand. The skill gives no position for it and says why.
- In the Manawatu River file the period and Z0 amplitude touch: `0106/1219134.2423` is 01/06 to 12/19 and 134.2423.
- GREEN ISLAND is numbered 354 in the file name and 254 inside. The analysis line in the Manawatu River file says station 79, not 148. Both get a note, and GREEN ISLAND is found by either number. Other analysis lines hold only the last digits of the station number and are treated as matching.
- "NUMBER OF VALID DATA", "AVERAGE" and "STANDARD DEVIATION" are the same in all 56 files, so they are not returned.

## Phase and time zone

The files say "TIME ZONE = 180" and do not explain it. The 180° meridian is UTC+12. This was checked on 30 December 2026 against LINZ's own 2026 tide table for Auckland: with times put into standard time, the mean M2 phase over 705 high waters was 206.6°. The file gives 204.5° for M2. If the phases were for UTC the table would have given about 192°. The same table names the reference date 31 December 2014, which is the file's midpoint date. A second check the same day predicted high and low waters at Auckland, Bluff and Westport from the constants: read as UTC+12 clock times they came within about 6 minutes of LINZ's tables, read as UTC they were 20 to 45 minutes out. A station whose file has another time zone gets a note.

## Errors

2 unknown station, constituent or option. 4 blocked, including an empty HTTP 202 reply. 5 unavailable. 6 changed page or file. A station search that matches nothing is a successful empty answer. A constituent that LINZ uses elsewhere but not at the chosen station is a successful answer with `not_published_here`.

The fixtures are the main part of the page and four unchanged station files from 30 December 2026.
