# Source notes

- Primary owner: GeoNet, run by Earth Sciences New Zealand
- Primary source: https://github.com/GeoNet/data/tree/main/moment-tensor
- Data licence: [CC BY 3.0 New Zealand](https://www.geonet.org.nz/policy). Dataset DOI 10.21420/MMJ9-CZ67
- Declared outbound hosts: raw.githubusercontent.com (data), github.com and www.geonet.org.nz (links only)
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

One request reads `moment-tensor/GeoNet_CMT_solutions.csv` (about 660 kB, 3,768 solutions from 2003-08-21 to
2026-12-11). All 3,768 rows were readable. The field list is in the
[README beside it](https://github.com/GeoNet/data/blob/main/moment-tensor/README.md).

## Reading the file

- The ID column is `PublicID`, though the README says `EVENT_ID`.
- `Date` is UTC to the minute. The file does not say so. It was checked against GeoNet's own origin times for
  2016p858000, 3366146 and 2026p931897. The seconds are always 00.
- `9999999` marks four events without an ID. They are returned with `public_id` null.
- `-1` for stations or variance reduction means the value was not available. These rows (Dusky Sound 2009 and Kaikōura
  2016) are USGS W-phase solutions. They come back as null with `external_agency_solution` true.
- Method 1 was used from 2003-08-21 to 2020-06-18. Method 2 is used since, and for some earlier events.
- Tensor elements and axis values are in units of 1e20 dyne.cm. `Mo` is in dyne.cm.
- The file holds no place names or fault names. GeoNet's earthquake page gives the locality.

`--bbox` and `--near` keep epicentres inside the area and run on the downloaded file. A row with a value outside its
possible range is left out, counted and named in `skipped`. GitHub's
[acceptable use policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies)
forbid excessive automated bulk activity.
