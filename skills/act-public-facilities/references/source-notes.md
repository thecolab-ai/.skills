# Source notes

- Primary owner: ACT Government
- Primary source: https://www.data.act.gov.au/d/5ba7-2j7e
- Data licence: See SKILL.md for individual terms
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23
The ACT asset registers use handover records and field audits. Each lookup checks Socrata view fields and asset count against one bounded table download before filtering locally. The fixtures are two sample rows per register from the Australian Capital Territory.

JSON includes the full register count, returned count and paging completeness. GeoJSON returns point features with the same metadata. The portal row update timestamp supplies latest_data and is flagged stale after 90 days. Each last_edited_date belongs to the individual asset.

Invalid filters, or no matches in a populated register, exit 2. A verified empty register exits 0 with no results and a note that access and condition are unknown. Access limits exit 4, network failure 5 and unverifiable tables 6.

The ACT data portal’s robots.txt asks for one second between requests.
