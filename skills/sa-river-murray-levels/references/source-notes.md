# Source notes

- Primary owner: Government of South Australia (WaterConnect)
- Primary source: https://www.waterconnect.sa.gov.au/River-Murray/SitePages/Daily.aspx
- Data licence: CC BY 4.0 (WaterConnect website)
- Declared hosts include the source page, apps.waterconnect.sa.gov.au for retrieval and creativecommons.org for the printed licence link.
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The daily table's own [JSON feed](https://apps.waterconnect.sa.gov.au/River.Murray.Water.Level.API/data) supplies the date and observations. Static HTML contains placeholders. Its current-level column specifies m AHD, separate from normal pool and historic flood levels. Match station names to the page's data-location attributes. The page labels “us” and “ds” as upstream and downstream respectively.

At verification the feed included Lake Alexandrina separately and omitted three table locations (Cadell, Waikerie and Cobdogla). Include those with unknown values unless readings appear. Reject duplicate keys, missing regular fields, unexpected stations or formats and reports outside the two-day window. If the roster changes, verify names and units against the table again. The JSON envelope uses `scripts/provenance.py`.

The fixture is the small daily report of 23 December 2026 reformatted for readability. WaterConnect, © Crown in right of the State of South Australia, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
