# Source notes

- Primary owner: Access Canberra
- Primary source: https://www.data.act.gov.au/d/fdzw-rncp
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the [register API](https://www.data.act.gov.au/resource/fdzw-rncp.json)
and [category API](https://www.data.act.gov.au/resource/suvi-r8vx.json).
The [register metadata](https://www.data.act.gov.au/api/views/fdzw-rncp.json)
and [category metadata](https://www.data.act.gov.au/api/views/suvi-r8vx.json)
specify Access Canberra, fortnightly updates and CC BY 4.0.

Each table has a count and maximum row edit query and a separate data request.
Allow one overflow sentinel above 500 register entries or 5,000 category rows.
Require a single edit timestamp per table, the same Canberra publication date
and matching numbers, types and entity and trading names. Mark the data stale
after 14 days. The source does not establish a current licensing decision.

The CSV comparison found 190 register numbers, 3,631 category rows, 13
registrations with no rows and one blank label alongside named categories.
The trimmed fixture includes two transporter registrations and a facility
with just one of its listed categories for parser testing.

The ACT data portal’s robots.txt asks for one second between requests.
