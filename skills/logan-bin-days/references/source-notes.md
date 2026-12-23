# Logan City collection records

- Authentication: none
- Last verified: 2026-12-23
- [ArcGIS layer](https://services5.arcgis.com/ZUCWDRj8F77Xo351/ArcGIS/rest/services/Logan_City_Bin_Collection/FeatureServer/0)

The service groups matching records by Collection_Day, Recycling_Week
and Green_Waste_Week. The CLI compares their summed counts with an
independent count for the same filter. It requests no property details
or geometry. The fixture contains two aggregate rows from Logan City
Council, CC BY 3.0 Australia as linked in SKILL.md.

latest_data is the layer's dataLastEditDate in UTC. The council describes
a quarterly update cycle. The client rejects a layer more than 120 days
old or edited in the future. retrieved_at uses UTC. The host's robots.txt
returned HTTP 403 when checked.

Exit 2 covers no matches and invalid options, 4 blocked or rate limited,
5 a network outage and 6 changed, stale or incomplete data.
