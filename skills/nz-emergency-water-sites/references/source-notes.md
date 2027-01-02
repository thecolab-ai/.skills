# Source notes

- Primary owner: Porirua City Council and Wellington City Council
- Primary source: https://services1.arcgis.com/kIwRm3UCyRHYbM8a/ArcGIS/rest/services/PCC_Community_Emergency_Water_Distribution/FeatureServer/0
- Data licence: Porirua: no licence stated. Wellington: CC BY 3.0 NZ, Wellington City Council
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Items: https://www.arcgis.com/home/item.html?id=2885423adcd548d4b2765fcbe4429978 (Porirua, 131 rows, no
licence stated) and https://www.arcgis.com/home/item.html?id=c6a47fbc2317457aa1e7290c49173e55 (Wellington,
45 rows, "Creative Commons 3.0 (NZ)", updated "as required").

Porirua:

- `role` rules, in order: "Community Supply Point" or "Community water supply point" is a tap stand. "Mobile Asset" is a mobile asset. "Spare unit" in the comments is a spare unit. A
  reservoir named in the equipment or location, unless the equipment is a bladder, is a reservoir. "Buffer
  Supply", "supply reserve" or "supply point for bladders" is a supply reserve, unless the same row is marked
  High or Medium, which is not clear. "Tap Stand" is a tap stand. Anything else
  is not clear.
- Total capacity is 0 for reservoirs described as holding millions of litres and for 5,000 L bladders.
  Early capacity holds 3 or 7 in three rows, which look like days. These rows get `capacity_conflict`.
- A few rows have the equipment and comments the wrong way round, so both are read for the role.
- Some units have no position. They are kept with blank coordinates.
- Addresses misspell places: Pukarua or Pukurua (Pukerua) Bay, Paramita (Paremata), Cambourne (Camborne),
  Pickarere (Pikarere) and Whitehose (Whitehouse). `MISSPELT` lets a search find them by the real name.
- Area names include the typing error "Porirua Wast". They are passed on as published.
- The layer's data changed in March 2026, though its summary says December 2022.

Wellington:

- Install date and type are blank in every row and are left out. The list was last changed in May 2025.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.
