# Source notes

- Primary owner: Auckland Council
- Primary source: https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/TrackTrailCycleway/FeatureServer/0
- Map source: https://www.arcgis.com/sharing/rest/content/items/4387e9e6a93f434ab4e9ac3845aabf4f/data
- Data licence: © Auckland Council. No explicit open licence identified
- Declared outbound hosts: services1.arcgis.com, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The map uses the layer's STATUS domain, a filter and a simplified legend. Read both services live. The filter excludes Closed, Closed Dieback, Proposed and Permanent. Null codes also fail its SQL NOT IN test. No match in the legend leaves the legend unknown. The field CONDITIONSOFUSE is labelled ParkLocation in this layer. A segment's OBJECTID can change across refreshes.

Fetch all matching IDs from the underlying layer, including records filtered out by the map. Read batches of 25 and check every ID. A changed filter, a segment outside the requested selection or a missing batch fails the query. A damaged segment or unknown code is identified by its object ID and skipped. If all matches are unreadable, the query fails. The literal `<Null>` denotes missing text. As a precaution for a copied layer with no guaranteed update interval, warn about data edits over 14 days old and reject future edits. Layer time and segment edit times are UTC. The legend has no separate timestamp in the map data response.

The fixture keeps one segment's selected attributes, the status domain, edit times and a trimmed map filter and legend. Its geometry is synthetic. No parcel boundaries, contributor names or map graphics are included.

The ArcGIS host refused robots.txt with HTTP 403, so its crawler rules are unknown.
