# Source notes

- Primary owner: Department of Conservation
- Primary source: https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/Drone_Zones/FeatureServer
- Data licence: CC BY 4.0, Crown copyright: Department of Conservation Te Papa Atawhai
- Declared outbound hosts: services1.arcgis.com, www.doc.govt.nz (only the first is ever requested, the rest appear in answers as links)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Item: https://www.arcgis.com/home/item.html?id=932aa5d8e2424475ad3927fc1dcf5bbc. DOC made the layer "to
support permissions applications for drone use on public conservation land".

- Layer 1 is research (`research_zoning`), 2 recreational (`recreational_zoning`), 3 commercial
  (`Commercial_zoning`, capital C). Each held 10,953 areas on 30 December 2026.
- `NaPALIS_ID` is unique in each layer and never blank, so the skill joins the three on it.
- 774 areas have no conservation unit number and two numbers cover two areas each.
- The service compares names letter by letter, macrons and apostrophes included. The skill asks loosely
  (`like` in `scripts/arcgis.py`) and then checks the words itself. It answers HTTP 404 to an address of
  about 2,000 characters, so the loose question is kept short.
- The map reaches the Chatham (about 176.5 west), Kermadec and subantarctic islands.
- Name searches stop at 400 matches to keep requests small.
- If a layer fails, matches from the other layers carry `partial: true`. Without matches the command fails.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.
