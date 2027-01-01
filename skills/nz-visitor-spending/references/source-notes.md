# Source notes

- Primary owner: Ministry of Business, Innovation and Employment
- Primary source: https://teic.mbie.govt.nz/teiccategories/datareleases/ivs-annual/
- Data licence: Crown copyright. See MBIE copyright and IVS data terms.
- Declared outbound hosts: teic.mbie.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23
The rolling annual dashboard loads this [JSON summary](https://teic.mbie.govt.nz/ste/data/views/theEconomy/demand/IVSAnnual/ivsAnnualSummary.json)
directly. Its chart labels supply the units. The summary carries a publication
timestamp without an offset, so retain its date only. Check it against
the newest rolling year end and today in Pacific/Auckland. The quarterly
release can lag the year end. Warn when the newest period is over 210 days old
to allow for publication lag and a delayed update.

The optional product view reads the dashboard's [product spend file](https://teic.mbie.govt.nz/ste/data/views/theEconomy/demand/IVSAnnual/ivsAnnualProductSpend.json)
with the same publication and period checks. Each country or purpose has
11 product categories. Preserve the published NZD amounts, flag missing
or unfamiliar products and check the two national series for conflicts.
Both views prefer printed labels to aliases and keep the original spelling.

Match by category within each breakdown and period. The seven series have
different sort orders. Reject conflicting national aggregates. Unknown,
absent or duplicate measurements leave gaps. An entire category omitted
from every series cannot be detected from an independent count.
A missing name or date selection exits 2, access blocks and rate limits 4,
network failures 5 and unverifiable data 6.

The dashboard links to MBIE copyright and the file points to the IVS download.
Their licence statements differ as described in SKILL.md. The trimmed fixture
keeps the file layout and metadata with synthetic values and example markets.
The data host returned 404 for robots.txt.
