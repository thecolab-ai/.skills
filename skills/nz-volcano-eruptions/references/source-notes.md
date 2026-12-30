# Source notes

- Primary owner: Smithsonian Institution Global Volcanism Program
- Primary source: https://webservices.volcano.si.edu/geoserver/GVP-VOTW/wfs
- Data licence: CC0 except where otherwise indicated
- Declared outbound hosts: webservices.volcano.si.edu
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The [GVP WFS documentation](https://volcano.si.edu/database/webservices.cfm)
provides the Holocene volcano and eruption layers. Use the New Zealand
country filter, then select eruptions by those numeric IDs and verify
the names. Includes offshore volcanoes as classified by GVP. The two
queries are independent. Compare all three WFS counts with each feature
list. Refuse incomplete responses, including results exceeding 200
volcanoes or 1,000 eruptions. Reject duplicate identifiers and show skips.
A missing volcano ID can exclude an unknown number of associated eruptions.

The [NZ table](https://volcano.si.edu/volcanolist_countries.cfm?country=New+Zealand)
shows how signed years, missing months and days (zero), uncertainties
and VEI correspond to the [database](https://doi.org/10.5479/si.GVP.VOTW5-2026.5.4)
at verification. JSON preserves GVP qualifiers literally. Human output
expands date bounds using the table's inclusive wording. Activity area
matches use the WFS `ActivityArea` field before any start-year filter.
No update interval
assumed. WFS response times do not date the underlying research.

The [GVP terms](https://volcano.si.edu/gvp_termsofuse.cfm) distinguish
database content from third-party photographs and other media. The
fixture trims the two WFS responses to matching records and counts.
No media included.
