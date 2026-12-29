# ACT tree point layer

- Authentication: none
- Last verified: 2026-12-23
- [ArcGIS layer](https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/ACTGOV_Tree_Assets/FeatureServer/0)

Read the filtered count and one ordered page with identical selection
criteria. Check spatial reference (WGS84), coordinates, filters, lengths,
duplicate IDs and the ArcGIS transfer flag against the expected page.
ArcGIS can return points just beyond map bounds. Exclude these after
checking the page and keep the original candidate offsets. Skip individual
records with unreadable attributes, edit times or geometry and report
the asset IDs and reasons. If an asset ID is missing or unreadable, use
`OBJECTID <number>` to identify the skipped row. A page with no verifiable points due to such
damage returns exit 6. Page identity, filter and count mismatches fail
closed. Source updates between requests can move rows.
Locations come from LOCATION, which can describe parkland or a street.

latest_data is editingInfo.dataLastEditDate. A layer last edited more than
366 days ago triggers a stale data warning. Individual LAST_EDITED_DATE
values are separate and may be much older. Both are converted from epoch
milliseconds to UTC. retrieved_at is the UTC fetch time.

Zero candidates exit 0. Exit 2 covers excluded candidates, bad filters and out-of-range offsets. Exit 4
means blocked or rate limited, 5 a network outage and 6 changed or
incomplete data. robots.txt returned HTTP 403 when checked.

Fixture excerpt from ACTGOV Tree Assets from ACTmapi
© Australian Capital Territory, CC BY 4.0. Two points and selected fields.
[Terms and disclaimer](https://www.actmapi.act.gov.au/terms-and-conditions).

ACTmapi’s robots.txt asks for 20 seconds between requests and excludes GPTBot on its website, while the separate ArcGIS service used here returned 403 for robots.txt.
