# Source notes

- Primary owner: Bay of Plenty Regional Council
- Primary source: https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/WellBoreLocations/FeatureServer/0
- Data licence: CC BY-ND 4.0, Bay of Plenty Regional Council
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Item: https://www.arcgis.com/home/item.html?id=fce8273f90b247c089c80dd94921eb68, "Record of consented
bores in the Bay of Plenty". The licence field sets out CC BY-ND 4.0.

- Every request asks for `BoreType = 'Geothermal'`. The register also holds cold and warm water bores.
- On 30 December 2026: 606 geothermal records, 497 in the Rotorua field, 106 with no field. 578 have a
  depth, 178 a temperature and 401 a drilling date, from 1941 to July 2026.
- Of the 106 records with no field, 91 fall in a box around Rotorua city, 7 near Kawerau, 5 around
  Rotoiti and 1 near Tauranga.
- Temperatures run from 0 to 800 °C as published. A value gets a `check` note, and is otherwise left alone,
  when it is 0 or below, or over 20 percent above the boiling point of water at the bore's depth (over
  350 °C where no depth is recorded). RR3684 (800), RR4001 (315) and RR10167 (283) are flagged. In all three
  the number equals the register's level of the measuring point in metres, so it looks like a slip.
- Rows carry the date of a bulk reload (28 December 2026) as their creation and edit date, so that
  date says nothing about when a bore was last checked.
- Editor names, submission comments, consent numbers and free-text purposes are never requested.
- Drilling dates are midnight New Zealand time in UTC milliseconds, negative before 1970.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.
