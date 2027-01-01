# Source notes

- Primary owner: Nelson Building Society
- Primary source: https://www.nbs.co.nz/interest-rates-and-fees
- Data licence: © NBS, all rights reserved
- Declared outbound hosts: www.nbs.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One read of the public, unpaginated HTML. NBS can change rates at any
time. Match normalised table headings, ordered rate labels, annual percent
units and dated footers. Fail on future table dates or structural changes.
Variable rate effective dates can be future dates. They appear in the footer
and in `variable_effective_from`. Business and Commercial rates carry
`qualifier` set to “from”.
The latest_data field is the newest selected table date. A date over
90 days old triggers a caution, since NBS gives no expiry schedule.
Totals count tables. rate_count counts verified rows. The skipped count and
list identify individual unreadable rates by table and label.

Checked the three home lending tiers, nine terms, both savings tables
and the Business and Commercial lending tables
against NBS. Fixtures retain trimmed table structure and labels with
synthetic dates, conditions and rates. No redistribution licence identified.
