# Source notes

- Primary owner: Northland Regional Council
- Primary source: https://services2.arcgis.com/J8errK5dyxu7Xjf7/arcgis/rest/services/Resource_Consents_/FeatureServer
- Data licence: © Northland Regional Council. Attribution and non-commercial use only.
- Declared outbound hosts: services2.arcgis.com, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The catalogue link on www.arcgis.com supplies terms. Reads use the public
FeatureServer layers metadata and query operations. Validate each layer and
its editingInfo.dataLastEditDate in UTC, then request object IDs by IRIS
reference, intersection or both and fetch matching features in batches of
40. Compare returned IDs
with each batch and reject transfer limits. Changes during retrieval may
still affect the result. A point, line and polygon can share a reference.
No applicant or contact fields are requested.

The nightly refresh claim is from the item description. Edit dates, which
can lag behind it, are layer-wide. The fixture uses trimmed response shapes,
schema names and substitute feature values. MIT covers the code.

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

A verified map query with no records exits 0 on the first page. Map coverage remains unknown.
