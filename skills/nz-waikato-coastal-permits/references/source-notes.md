# Source notes

- Publisher: Waikato Regional Council
- Primary source: https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_AUTH_ACTIVE_RESOURCE_CONSENTS_EXT/FeatureServer/0
- Hosts: `services.arcgis.com` is read. `www.arcgis.com` is only linked, for the item pages and terms.
- Authentication: none
- Last verified: 2026-12-30

| Command | Layer | Item |
|---|---|---|
| `permits` | `WDP_AUTH_ACTIVE_RESOURCE_CONSENTS_EXT/FeatureServer/0` | `65aec83c68294b28b9e7dca376228904` |
| `applications` | `APPLICATION_ACTIVITIES_LODGED_POINT_EXT/FeatureServer/0` | `597f2ef844dc4ba787ec1ac0a6d00956` |

Each run checks the item id and field names, asks for a count, then pages by `OBJECTID` until the count is met. A zero count is
the proof of an empty answer. A short page, a repeated record or a record from outside the area exits 6.

Filter: `SUBLAYER LIKE 'Coastal%' AND ACTIVITY_TYPE='Coastal Permit'`. On 2026-12-30 the coastal group had 3,030 permit points, of
which 318 were water permits (mostly dams), and 134 application points, of which 28 were. All 3,164 parsed.

`HOLDERS`, `APPLICANTS`, `ADDRESS`, `AUTHORISATION_ADDRESS`, `NAME`, `DESCRIPTION` and `DESCRIPTIVE_TEXT` exist and are never requested.

Dates are midnight UTC and are read as calendar dates. `latest_data` is the layer's `dataLastEditDate`, the time of the council's
last reload, not the age of any record. The council describes the applications layer as undecided applications that remain until
the next refresh after a decision. On 2026-12-30 its newest coastal lodgement was 2025-12-19 although the layer had been
reloaded the day before, so the skill warns when the newest is over 60 days old.

Consent numbers look like `AUTH140110.01.01` or `AUTHW1234.01.01`, applications like `APP147245` or `APP103960_01`.

Exit codes: 0 answered (also when empty), 2 bad request or unknown number, 4 blocked or limited, 5 unavailable, 6 changed or
inconsistent source. The service host answers its robots.txt with HTTP 403, so there are no crawler rules to read.
The council's general map terms page could not be read from this network.
