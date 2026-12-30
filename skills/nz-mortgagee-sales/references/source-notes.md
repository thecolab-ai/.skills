# Source notes

- Primary owner: Mortgagee Sales Specialists
- Primary source: https://mortgageespecialists.co.nz/listings
- Data licence: Personal non-commercial reference only without prior written consent
- Declared outbound hosts: mortgageespecialists.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read a single public GET. The [terms](https://mortgageespecialists.co.nz/terms)
restrict use to personal non-commercial reference without prior written consent.
The site welcomes crawlers in robots.txt. Return links to Harcourts and Grenadier
without visiting those domains. Exclude images, contacts and enquiries.

Current and sold cards occupy separate grids. Count links against the chosen
grid, reject pagination indicators and check badges, details, unique destinations and both grid boundaries.
No independent total, page timestamp or refresh schedule is shown. A card
removed in full is undetectable. Treat all availability as unknown. Compare
explicit NZ auction or tender times with retrieval time using Pacific/Auckland
as an assumption. Do not equate elapsed dates with sales or use an event date
as the source update date.

Exit 2 indicates invalid input or no match in a populated section, 4 blocked or rate limited, 5
network failure and 6 changed structure or no verifiable match in a damaged
section. An isolated card with unknown terms or missing data is skipped
when other matching cards can still be verified.
The fixtures retain only trimmed markup with sample values substituted.

A verified empty listing exits 0. No properties listed in this section. Sale and availability unknown.
