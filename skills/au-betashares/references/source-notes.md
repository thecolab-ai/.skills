# Source notes

- Primary owner: Betashares
- Primary source: https://www.betashares.com.au/fund/
- Data licence: Personal reference only. Copyright and redistribution restrictions apply.
- Declared outbound hosts: www.betashares.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads the [fund directory](https://www.betashares.com.au/fund/).
Select the table beneath the All funds heading and require the printed
row count. A header-only table precedes it. Repeated category tables follow.
Use the visible percentages. The sort metadata can treat absent data as
zero and can have different precision. Check the per-cell period labels
and verify the visible fund name and code against the row attributes.

The performance footnote supplies the date. Fail on future dates and warn for data
over 62 days old (roughly two monthly reporting periods), measured against
Australia/Sydney. The performance date does not date management costs.
The fixture uses the page's table structure with invented data and condensed
notes. No provider figures are bundled. The website is for personal reference
by Australian residents. See the [terms](https://www.betashares.com.au/terms-conditions/).
