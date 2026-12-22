# Source notes

- Primary owner: Ministry of Business, Innovation and Employment (MBIE); run by Fresh Information Ltd
- Primary source: https://teic.mbie.govt.nz/teiccategories/datareleases/adp/
- Data licence: CC BY 4.0 (see below)
- Declared outbound hosts: teic.mbie.govt.nz
- Access mode: public-download (one CSV)
- Authentication: none
- Last verified: 2026-12-22 (data to October 2026)

## Licence check, 22 December 2026

The data page states no licence. Its footer links to https://www.mbie.govt.nz/copyright, which returned a bot challenge
from two networks. Two other sources agree on CC BY 4.0:

- Search results for that page say MBIE's material is licensed under CC BY 4.0 unless stated otherwise, and that
  third-party material is excluded.
- Figure.NZ republishes this dataset and lists it as CC BY 4.0: https://figure.nz/table/YToRXde9wBeviO0J

Someone who can open MBIE's page should confirm it once by eye.

## Tourism data left out

- **Monthly Regional Tourism Estimates (spending).** data.govt.nz lists them as CC BY 3.0 NZ, but MBIE paused the series
  and cancelled the 30 October 2026 update because a review "identified concerns" with the method. A replacement, card
  spending only, is due in early 2027.
- **Tourism Volumes and Flows (visitor counts).** Built by Vistr Ltd from mobility data. No licence for this series was
  found, and MBIE's general licence excludes third-party material.

## The file

`ADP_All_Measures.csv`: about 460,000 rows, one per month, area, property type and measure. Every measure must be present
once for a month and area, and the newest month must include the national total, or the command stops.

- `Flag` is `c` for confidential and `na` for not available. Some flagged rows hold a `0`, which is not a real zero.
- Rates are fractions in the file and are shown as percentages. Some counts use forms such as `1.00E+05`.
- Area types are `RTO` (tourism region), `TA` (council district) and `RC` (regional council). MBIE revised the whole
  series to new tourism region boundaries in 2026.
