# Source notes

- Primary owner: Hunter Water Corporation
- Primary source: https://services7.arcgis.com/9nlQUywsHzFwAwIM/arcgis/rest/services/Outage_Map_Primary_View/FeatureServer/0
- Data licence: © Hunter Water Corporation. Permission restrictions apply.
- Declared outbound hosts: services7.arcgis.com, www.hunterwater.com.au (map link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Hunter Water embeds its [public outage experience](https://experience.arcgis.com/experience/d1333b638c6c42e6b2bc18ddc90ef6d4) on the [outages page](https://www.hunterwater.com.au/water-and-environment/your-water-supply/current-water-outages). The [web map](https://www.arcgis.com/home/item.html?id=d1bc22b82ac14ae8bf46fdb3795c0048) has four point layers with outage_status filters over the same [view](https://www.arcgis.com/home/item.html?id=73c65b5d60e24bf392914fe206264dde). Rows without that status appear in none of the four. The CLI omits them and rejects unfamiliar codes. Suburb search uses suburbs_impacted, not a spatial intersection. Street search checks both published street lists locally. Only the aggregate no_impacted_parcels count is requested. No geometry, individual parcel identifiers or caller details are requested.

Three bounded GETs read layer metadata, classified object IDs, then selected attributes. The zero-match probe with `AND 1=0` returned empty ID and point arrays with unique ID metadata and no field definitions. Both replies are in `empty.json`. Reject duplicated, changing or truncated sets. Within a verified set, report unreadable points by object ID and fail if no readable match remains. The layer declares UTC date fields in milliseconds. Use NSW local time for display. The current outage popup interprets duration as hours and treats zero as unknown. The layer edit time is separate from individual events. The map refreshes points every two minutes. A local safeguard flags edits older than 15 minutes and rejects edits more than two minutes ahead. No cache.

Matching empty arrays with the full set of typed fields also remain valid. Blank suburb and street labels mean unknown. Distinct map points can share a request ID, so counts refer to points.

Exit 2 means invalid input or no match, 3 missing time zone, 4 blocked, 5 network failure and 6 unusable map. The ArcGIS robots file returned HTTP 403 while the public feature service was accessible. The fixture models the selected fields with fictional listings under the [source reuse constraints](https://www.hunterwater.com.au/copyright-and-disclaimer).
