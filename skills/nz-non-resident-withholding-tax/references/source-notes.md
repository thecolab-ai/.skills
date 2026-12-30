# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/nrwt-rate-for-dta-countries
- Data licence: Crown copyright, CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET. On 26 December 2026 the short URL and IRD's
[canonical page](https://www.ird.govt.nz/income-tax/withholding-taxes/non-resident-withholding-tax-nrwt/deduct-nrwt-at-the-right-rate/nrwt-rates-for-dta-countries)
returned identical schedules. Both HTTPS paths are accepted.
The fixture trims the three IRD tables, conditions and page
date, removing widths and indentation. The parser checks 41 places and
five qualified rates per place, the legend and additional rates.
A malformed place or duplicate name is omitted and identified in the notice.
The duplicate check uses the same aliases as the lookup. If two rows
resolve to the same place, the result omits both and keeps the original labels in the notice.
If at least half the rows fail, or a requested place cannot be verified in
a partial list, the lookup exits 6. Aliases only filter the published rows. A change
to the number of agreements requires review. No update schedule assumed.
See [IRD copyright](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright).

Reject future page dates and warn on updates over 365 days old.
Exit codes are 2 for input, 4 for blocks or rate limits, 5 for other
network failures and 6 for changed tables or suspect dates.
