# Source notes

- Primary owner: Queensland Fire Department
- Primary source: https://services1.arcgis.com/vkTwD8kHw2woKBqV/arcgis/rest/services/Tsunami_LGA_AEIP_Data_V2/FeatureServer/0
- Data licence: State of Queensland (Queensland Fire Department) CC BY 4.0 for QFD website material with exceptions. Third-party rights may apply. https://www.fire.qld.gov.au/copyright
- Declared outbound hosts: services1.arcgis.com, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The QFD page links [the public viewer](https://publicsafetyqld.maps.arcgis.com/apps/webappviewer/index.html?id=1f16ad1030724ef2ae60033ae955e372).
Its map 32c1f9d2f16b471c86666a17b37b81c8 must still show the same unfiltered
polygon layer. Check editingInfo.dataLastEditDate in milliseconds and
compare the spatial ID query against a separate feature query. Never use
the web application modification time to date the underlying geography.
Updates are irregular. This is a lookup of the published map edition only.

The trimmed Townsville box fixture contains state-supplied attributes
from the State of Queensland (Queensland Fire Department), with no polygon.
Offline geometry tests use synthetic rings. Exit 2 indicates bad coordinates,
4 blocked access or rate limiting, 5 a network outage and 6 a changed map,
inconsistent query results or no verifiable records among matching IDs.
