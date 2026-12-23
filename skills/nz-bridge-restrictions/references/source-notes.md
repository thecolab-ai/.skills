# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi
- Primary source: https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/50Max_RoadRestrictions/FeatureServer
- Data licence: CC BY 4.0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read 50MAX layers 2 and 3 separately. The [Higher Mass local bridge layer](https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/Bridges_Not_Permitted_To_Cross/FeatureServer/0)
is a different register. The corresponding item pages in SKILL.md give
the coverage descriptions and licences. On verification the 50MAX layers
held 13 and 1,161 points and HPMV local held 226.

Request all IDs for one layer and compare every ordered GeoJSON page
with the sorted ID list. The local 50MAX service flags an exceeded transfer
limit at 1,000. Fail on missing or duplicate IDs, an unexpected continuation,
an unrecognised removal flag or a count over 10,000. Page requests can
observe different edits even with the same IDs. No update interval is
assumed. Reject a future edit timestamp or an edit over 90 days old as
a precaution against a stale feed.

Fixture data © NZ Transport Agency Waka Kotahi under CC BY 4.0.
The fixture retains selected layer metadata and fields for four actual
points including the final point on the second 50MAX local page.
