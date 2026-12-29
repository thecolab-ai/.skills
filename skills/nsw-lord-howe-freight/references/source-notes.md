# Source notes

- Primary owner: Birdon Island Trader
- Primary source: https://www.islandtrader.com.au/schedule/
- Declared outbound hosts: www.islandtrader.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Validate all four headers and every cell’s data-title. Ignore empty spacer
rows. The final row can end at the closing tbody without an explicit tr
end tag. Validate weekdays independently and check voyage sequence before
filtering. There is no independent total or advertised refresh cadence.

The delivery page supplies its own modification timestamp. Warn if a page is over 366 days old or all voyages have passed. A damaged voyage is skipped and identified. An unverifiable schedule, missing delivery fields or an inconclusive lookup exit 6. Invalid inputs exit 2, access refusals 4 and network failures 5.
The fixture uses the table’s trimmed markup with substitute IDs and dates.
[Birdon consignment terms](https://www.islandtrader.com.au/terms/) apply to freight.
