# Source notes

- Primary owner: Anaconda Group
- Primary source: https://www.anacondastores.com/en-au/store-finder
- Data licence: Personal, non-commercial use only
- Declared outbound hosts: www.anacondastores.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public store sitemap is a single XML URL set. Keep only state/place
paths ending in an Anaconda branch ID. It also links to numeric supplier
pages. The sitemap and store finder may differ. No fixed refresh schedule
is stated. No results are cached.

Use one live detail page per lookup. Check the canonical link, store ID and
state. Read the visible contact fields, services, seven standard weekday
rows and both columns of special dates when present. Ignore the transient
open-now label. No personal location, forms or cookies are needed.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
branch live. Fixtures trim the observed markup and substitute a sample
store identity. Invalid input exits 2, access refusals 4, network failures 5
and schema changes 6.
