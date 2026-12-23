# Source notes

- Primary owner: Bay of Plenty Regional Council
- Primary source: https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/BoatRamp/FeatureServer/0
- Data licence: Boat Ramps © Bay of Plenty Regional Council. CC BY-ND 4.0.
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

[Web map](https://www.arcgis.com/home/item.html?id=9608b4c369244af0926696c853decc17)
and [council dataset](https://www.arcgis.com/home/item.html?id=dc74ed9482bb45f297bed110e1f5dbba)
checked against the public service. The host refused robots.txt (HTTP 403)
but served public queries unauthenticated.

Three read-only requests fetch the layer edit timestamp, full object ID
index and WGS84 GeoJSON with explicit ramp fields. Reject transfer limits,
invalid points or ID differences before local filtering. The council
describes public ramps but includes private and closed points. No field
supplies a last inspection time. Retain all returned features unchanged
in machine output. The text view formats nulls as unknown.

The fixture contains four council features from that same query restricted
to IDs 17, 27, 35 and 59. Boat Ramps © Bay of Plenty Regional Council
[CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/).
Source and licence apply to these records.

Exit 2 indicates bad filters or no match, 4 blocked or rate limited, 5
network failure and 6 changed or incomplete data. JSON envelopes use
`scripts/provenance.py`.
