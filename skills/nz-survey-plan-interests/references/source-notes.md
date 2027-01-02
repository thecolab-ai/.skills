# Source notes

- Primary owner: Herenga ā Nuku Aotearoa, the Outdoor Access Commission
- Primary source: https://maps.herengaanuku.govt.nz/maps/rest/services/Property/MapServer
- Declared outbound hosts: maps.herengaanuku.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Licence: [CC BY 4.0](https://www.herengaanuku.govt.nz/copyright-and-attribution). The
  [service metadata](https://maps.herengaanuku.govt.nz/maps/rest/services/Property/MapServer/info/iteminfo?f=json)
  asks users to state when the data was acquired and that it may now be out of date.
- robots.txt: the map host answers 501, the main site 404.

The Commission serves its own monthly copy of LINZ cadastral layers, so no LINZ key is needed.

| Layer | Holds | Used for |
|---:|---|---|
| 1 | 894,995 non-primary areas | the answer |
| 2 | 9,213 non-primary lines | the answer |
| 4 | primary parcels (lots) | telling an empty plan from an unknown one |
| 5 | titles | newest issue date only |

## What the fields hide

- `affected_surveys` is a list ("DP 614538, DP 625549"). An exact match on one plan, as in the first research
  note, misses 8,968 areas and 226 lines. The skill matches whole entries within the list.
- 3,606 areas have no list, and 3,359 of them name the plan only in `appellation`. They are matched there.
- The server compares capital letters exactly, so references are put in capitals first.
- Old numbers repeat: DP 5667 is five plans, in Canterbury, Marlborough, Otago, Southland and Taranaki.
- Areas are square metres. `calc_area` 237 agrees with a mapped area of 236.55 in NZTM (EPSG:2193).
- Only 10,847 areas carry `survey_area`.
- A search inside text takes the server 2 to 9 seconds, so the loose test is used for numbers of five or more
  digits and the exact ones for shorter numbers.

Checked on 30 December 2026: 503 real records covering 26 types were read with none skipped.
The fixture uses trimmed source rows with some plan numbers changed so that they share one plan.
