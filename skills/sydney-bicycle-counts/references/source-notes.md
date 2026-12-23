# Source notes

- Primary owner: City of Sydney
- Primary source: https://services1.arcgis.com/cNVyNtjGVZybOQWZ/arcgis/rest/services/Twice_Yearly_Bicycle_Count_Data/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Join the annual selection from the count table to the
[location layer](https://services1.arcgis.com/cNVyNtjGVZybOQWZ/arcgis/rest/services/Twice_Yearly_Bicycle_Count_Locations/FeatureServer/0)
by SiteID. Check the schemas, independent counts and transfer flags. Refuse
a response that needs further pages. Filter by month after trimming
whitespace, including the October 2018 label at site 25.

latest_data is the requested month verified against returned observations.
Historical surveys do not expire. Reject a survey later than the current
UTC month. Withhold duplicate site observations, ambiguous joins and counts
that disagree with the sum of the six hours. Mark partial and identify
skips, including year records that cannot be assigned to a month.

The sample trims City of Sydney records retrieved 23 December 2026.
Exit 2 indicates invalid input or no match, 4 blocked or rate limited,
5 a network error and 6 unverifiable data. Machine errors include provenance.
