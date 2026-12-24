# Source notes

- Primary owner: Stats NZ
- Primary source: https://www.stats.govt.nz/indicators/international-travel-provisional/
- Data licence: CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the indicator page's embedded pageViewData, check LastUpdatedDate
and NextUpdatedDate, then follow the single weekly international travel
statistics ZIP. The four-week headline and daily movements archive have
different coverage. Reject future pages and warn on pages past their next update.

Check agreement between document title, archive name, the two CSV member
names and the selected CSV's Run_date and last Sunday. Stream the selected
CSV with strict columns, consecutive Sort_order, provisional status P,
arrival direction, distinct category combinations and a national total
for each consecutive week. There is no independent row count. Never
infer a zero or replace rounding with a sum.

The fixture keeps two rows per week for two weeks from each series in
the [22 November 2026 archive](https://www.stats.govt.nz/assets/Uploads/Provisional-international-travel-statistics/Provisional-international-travel-statistics-week-ended-22Nov2026.zip).
Sort_order is renumbered and page metadata is trimmed.

Stats NZ asks for at least 10 seconds between requests in robots.txt.
