# Source notes

- Primary owner: Australian Capital Territory
- Primary source: https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services/ACTGOV_ACTIVE_DEVELOPMENT_APPLICATIONS/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services1.arcgis.com, www.actmapi.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The companion [completed layer](https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services/ACTGOV_COMPLETED_DEVELOPMENT_APPLICATIONS/FeatureServer/0)
uses the same ArcGIS query interface. Both layers publish dates encoded
at UTC midnight. The CLI keeps the calendar day and leaves codes verbatim.
OBJECTID identifies a feature within a snapshot and breaks ordering ties
after lodgement date and DA number.

Each request checks dataLastEditDate, queries the matching row count,
then verifies a single page against that count and the transfer flag.
The reader warns about a layer edit older than three days as a freshness
precaution. This is a reader threshold, with no guaranteed update interval.

Confirmed zero matches exit 0. Invalid input and offsets exit 2, denied access 4, network failures 5
and inconsistent data 6. The fixtures select attributes from ACTmapi Active
and Completed Development Applications © Australian Capital Territory,
CC BY 4.0. See the [terms and disclaimer](https://www.actmapi.act.gov.au/terms-and-conditions).

ACTmapi’s robots.txt asks for 20 seconds between requests and excludes GPTBot on its website, while the separate ArcGIS service used here returned 403 for robots.txt.
