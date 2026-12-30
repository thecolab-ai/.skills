# Source notes

- Primary owner: City of Moreton Bay
- Primary source: https://services-ap1.arcgis.com/152ojN3Ts9H3cdtl/ArcGIS/rest/services/MyStreet/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services-ap1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The MyStreet development applications layer supplies point features. ArcGIS
projects the query envelope from EPSG:4326 and returns GeoJSON in EPSG:4326.
Each lookup checks layer metadata, the count for the same filters and a
single page for positive counts. OBJECTID breaks lodgement time ties within
the snapshot and can change on refresh. Use the full
FORMATTED_APPLICATION_NUMBER for reference lookups. Older references such
as DA/37251/2018/V4CHG/2 put the number before the year and can refer to
changes lodged much later. A reference-only query omits the envelope and
returns a null `meta.bbox`. `meta.filters` gives any exact text filters.

DECISION_TYPE_CODE is independent of STATUS_DESCRIPTION. For example,
DA/2026/0002 showed Current with code DASTOPACC on 27 December 2026.
SA1_MAIN16, SA2_MAIN16 and SA3_CODE16 are the layer's 2016 statistical
area identifiers, preserved as strings. The layer supplies no street address.

The CLI checks the transfer flag, row count, point bounds and IDs. It
warns on dataLastEditDate older than 14 days as a freshness precaution.
The application times are ArcGIS UTC milliseconds displayed in AEST.
They need not represent exact real-world event times.

Offsets past the end or bad filters exit 2, access denial 4, network failure 5
and inconsistent pages, changed destinations or wholly unusable pages 6.
A trailing slash or equivalent query encoding is allowed on the same HTTPS
endpoint. A conflicting layer name or geometry type fails. If either is
absent, only validated nonempty DA pages can be returned, with a warning.
Omitted decision or statistical area codes produce a warning and null values.
A decision filter still requires a matching published code. Mixed pages
retain valid points and identify skipped rows by position, OBJECTID and DA
number where available. The fixture selects two council features and
metadata under CC BY 4.0, with decision and area codes checked by DA
reference on 27 December 2026. Tracker links are passed through to the user.

ArcGIS returned HTTP 403 for robots.txt, so the map host's crawler rules could not be verified.

The zero-count fixture came from the live query for the WGS84 box
`153.15,-27.25,153.151,-27.249` on 26 December 2026.
