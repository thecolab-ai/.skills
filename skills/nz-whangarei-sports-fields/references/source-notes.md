# Source notes

- Primary owner: Whangarei District Council
- Primary source: https://services1.arcgis.com/RfTgcgHraFPg7Fq4/arcgis/rest/services/Is_the_Game_On_view/FeatureServer/0
- Data licence: Personal, informational and non-commercial use only (Whangarei District Council website terms)
- Declared outbound hosts: services1.arcgis.com, www.wdc.govt.nz (only the first is ever requested, the rest appear in answers as links)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Item: https://www.arcgis.com/home/item.html?id=caf5684b79c34380bb2a8b4d0dca1bba, "a layer providing
winter sports code field status information for Whangarei district".

- `Field_Status` is a coded value. `Maintain` displays as "Closed - Maintenance" and `Weather` as
  "Closed - Weather". The layer's own domain supplies the labels.
- One status value embeds a phone number. The skill keeps the words before it and drops the number.
- `EditDate` is UTC epoch milliseconds. The layer labels it "Inspection Date", but it changes with
  any edit, so the skill calls it `last_updated`. Creator and editor names are never requested.
- Two fields have no ground name (`Oakura 1`, `Okara 1`) and `Okara 2` is filed under Oakura
  Sportsfield. These are kept as published.
- On 30 December 2026: 97 records, 80 open, 14 maintenance, 2 closed, 1 non-council, newest edit
  18 December 2026.
- The fixture holds real records with staff names removed.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.
