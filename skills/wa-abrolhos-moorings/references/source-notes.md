# Source notes

- Primary owner: Department of Primary Industries and Regional Development, Western Australia
- Primary source: https://catalogue.data.wa.gov.au/dataset/abrolhos-islands-public-moorings
- Data licence: CC BY 4.0 map. Separate DPIRD website terms for tables.
- Declared outbound hosts: catalogue.data.wa.gov.au,public-services.slip.wa.gov.au,www.dpird.wa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Verify the catalogue still lists [map layer 8](https://public-services.slip.wa.gov.au/public/rest/services/SLIP_Public_Services/Transport/MapServer/8) and the CC attribution licence. Request WGS84 points. Compare with all four tables on the [DPIRD mooring locations page](https://www.dpird.wa.gov.au/individuals/recreational-fishing/marine-protected-areas/houtman-abrolhos-islands/houtman-abrolhos-islands-mooring-locations/). Its introductory total was 36 at verification while both directories listed 41 distinct numbers. Five depths differed. Do not resolve these conflicts.

Join by numeric part of the AI code. Keep only the name and depth from each table row. Fail on missing or duplicate numbers, a transfer flag, a changed table heading or a future date. No common refresh interval is known. The catalogue date came from last_updated_on and the page timestamp from article:modified_time.

The map fixture is a four-point extract from 2026-12-23 under CC BY 4.0, attributed in SKILL.md. The test builds synthetic web tables under the same schema without copying website material.
