# Source notes

- Primary owner: Auckland Council
- Primary source: https://services1.arcgis.com/n4yPwebTjJCmXB6W/ArcGIS/rest/services/Park_Fixture_Furniture/FeatureServer/0
- Data licence: CC BY 4.0, Auckland Council. No copying of a substantial amount without its written consent
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Items: https://www.arcgis.com/home/item.html?id=6791310ce58c45649be085c94bd6364f (13,018 records) and
https://www.arcgis.com/home/item.html?id=32650b8d6d0f4483933290faa35cddcd (2,015 records).

Licence field of both: "They are provided under the Creative Commons Attribution 4.0 International
licence. You are not permitted to copy or republish any substantial amount of the information from this
website without the prior written consent of Auckland Council." It also says the information "may not be
used for the purposes of any legal disputes" and is "illustrative and indicative only".

- `SITE` is the join key and is text. Park names were unique to a site on 30 December 2026.
- Site 24858 is listed under two local boards. A board search sees only the records under that board.
- Fourteen records have no park number, name or board. A search by point counts them as skipped and gives
  the place of any that fit.
- Ten descriptions start with `CLSD` (closed). The three barbecues at Outhwaite Park are all closed.
- "Fitness Station" also holds dog agility gear, described as `DOGS-`.
- "Playspace - Public Access" is mostly courts. The description decides.
- Libraries are in the buildings list. They are left out.
- A few names are garbled in the source ("Te KÄ" plus a control character for "Te Kāwai"). They are
  repaired when the bytes decode cleanly.
- Before an empty answer, the skill checks that the council still uses the label it searched for.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.
