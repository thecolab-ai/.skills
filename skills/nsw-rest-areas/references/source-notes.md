# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/nsw-rest-areas
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The CKAN package lists active and discontinued exports. Match the specific
NSW Rest Areas CSV identifier and name, verify file size and unique area
numbers. Withhold all rows sharing a repeated number. Report unreadable
rows by one-based data position, number and name where available.
If an older file omits LGA, region or responsible authority, report
the missing columns and leave their values unknown. An LGA search
requires the LGA column and exits 6 if it is absent.
`listed` counts readable sites. No temporary closure feed is queried.
Warn on a release or latest row over 93 days old (client threshold measured by Sydney calendar date).
The December 2026 file had November record dates. Empty facility fields
are common. The directory's decimal points were within a few metres of
the corresponding KML for Holbrook, Blue Metal and Borella VC. Use for
approximate display only. Fixtures retain five rows and relevant columns.
