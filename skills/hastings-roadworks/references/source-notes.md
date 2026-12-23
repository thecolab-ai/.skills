# Source notes

- Primary owner: Hastings District Council
- Primary source: https://services1.arcgis.com/8L3DQUzjrkgEmDpQ/arcgis/rest/services/Roadworks_Public/FeatureServer
- Data licence: Council copyright, no open licence identified
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [road works page](https://www.hastingsdc.govt.nz/services/roads-and-streets/road-works/)
embeds [the council app](https://experience.arcgis.com/experience/1b169cfe79c44859b8a948036aed6109).
Its web map 894636d4a631417da8cf21a44ebaa82a references
[Roadworks_Public](https://www.arcgis.com/home/item.html?id=771bd4b5c1124de08c11e62d61d67009).
Read only STATUS = 'Roadworks' from layers 0 and 1. Request no contact
fields. A layer's dataLastEditDate is the last data edit, not a row date.
Update frequency is unknown. The 120-day cutoff is a conservative local
check. latest_data is the newer edit. Both edits are included. Convert UTC
epoch milliseconds to local time and preserve times even for apparent
date-only entries. Never infer a precise closure window from those times.

Compare each unpaged GeoJSON result to the corresponding object ID list.
Reject transfer limits, duplicates, incomplete geometry or mismatched IDs.
The fixture retains the live response structure with invented works,
coordinates and dates because no reuse grant appears on the item.
[Council copyright](https://www.hastingsdc.govt.nz/our-council/about-this-site/copyright-and-privacy/)
and [online transaction terms](https://www.hastingsdc.govt.nz/our-council/about-this-site/terms-and-conditions/)
reviewed. No transaction or sign-in is used.
