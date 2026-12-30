# Source notes

- Primary owner: Logan City Council
- Primary source: https://services5.arcgis.com/ZUCWDRj8F77Xo351/arcgis/rest/services/Logan_City_Undecided_Development_Applications/FeatureServer/0
- Data licence: CC BY 3.0 Australia
- Declared outbound hosts: services5.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The companion [decided layer](https://services5.arcgis.com/ZUCWDRj8F77Xo351/arcgis/rest/services/Logan_City_Decided_Development_Applications/FeatureServer/0)
uses the same ArcGIS query interface. The CLI requests attributes without
geometry. It removes the Application_ prefix. Development_Type_De is the
development type description and InitialDecision_Dat the initial decision
date. ArcGIS encodes those calendar dates at UTC midnight. OBJECTID is the
within-layer ordering tie-breaker and can change on refresh.

Each search reads layer metadata, counts matching rows and reads one page.
Both layers support the SQL LIKE class `[- ]` for a hyphen or space.
Only the script inserts this pattern. The same filter drives both requests.
Preserve literal punctuation and spacing alongside the folded search when
needed for addresses such as THE PROMENADE - BROWNS PLAINS. Escape any
apostrophes in the literal. Missing lot/plan, zone or division returns null.
Warn if dataLastEditDate is over three days old. An inconsistent page,
contradictory filter or changed layer time reference fails validation.
Skip individual malformed rows, including dates outside the expected
convention. Reject a populated page with no readable rows. The nightly update can change
results between requests. A verified zero succeeds. Invalid filters or offsets past the end exit 2, blocked
access 4, network failure 5 and inconsistent source data 6.

Fixtures contain selected Logan City Council attributes and layer metadata
under CC BY 3.0 Australia. The sample omits applicants and replaces property
addresses and descriptions with null.

The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
