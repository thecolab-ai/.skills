# Source notes

- Primary owner: Retrolens (Te Uru Kahika)
- Primary source: https://services1.arcgis.com/ligOmcZkuYGDjlNm/arcgis/rest/services/Retrolens_Refresh_Data/FeatureServer/1
- Data licence: Images CC BY 4.0 (Retrolens), frames marked Crown copyright. The catalogue layer states no licence
- Declared outbound hosts: services1.arcgis.com, files.interpret.co.nz, retrolens.co.nz (only the first is ever requested, the rest appear in answers as links)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Item: https://www.arcgis.com/home/item.html?id=8a514bdf3ae34829a32e11792e205362, "PROD layer for
Retrolens data". Its licence field is blank. The Retrolens website's own text says "The images are
released under the Creative Commons Attribution 4.0 International license".

- Layer 1 holds frame outlines. Layer 0 holds photo centres and misses frames that cover a point away
  from their middle.
- `Date` is midnight **UTC**, not New Zealand time, checked on 4,000 frames from Otago, Northland,
  Waikato and Canterbury and against the frame files. It is negative before 1970. Five frames have no
  date: `frames` lists them first and `flights` last.
- `Scanned` is `Y` for 345,356 frames and blank for 2,125, which also have no file name.
- Links are built as `https://files.interpret.co.nz/Retrolens/Imagery/SN{survey}/{file}/thumbnail.jpg`
  and `/metadata.json`. Fourteen frames from seven regions and decades all answered on 30 December
  2026. The skill builds these links and does not fetch them.
- Altitude is left out because the source gives it no unit.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.
