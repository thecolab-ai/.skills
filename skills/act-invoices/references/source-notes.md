# Source notes

- Primary owner: ACT Government
- Primary source: https://www.data.act.gov.au/Government-and-Transparency/Notifiable-Invoices-Register/kzmf-7uhp
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [view metadata](https://www.data.act.gov.au/api/views/kzmf-7uhp)
identifies AUD, records the latest payment date in the column summary and
gives the register update timestamp. ACT reports publication within 21 days
of month end. After the 21st expect at least the previous month's payments.
Before then allow one more month. Warn on stale dates and reject future dates. Use local
ACT dates with Australia/Sydney daylight saving.

Query the [public API](https://www.data.act.gov.au/resource/kzmf-7uhp.json)
twice with the same filter for count and page. Allow a second between
requests. The source can change between pages. Recheck totals before
combining them. Source row IDs distinguish entries within this extract.

At verification the coverage label ended in October 2026 while the API
included November payments. A few rows predate the stated July 2015 start.
Invoice receipt dates are often absent before July 2017 and sometimes
later. Some contract numbers and payment amounts are missing. Agency codes
and the contract column are returned as supplied. See the register
description for agency names and legacy codes.

A verified zero-match first page exits 0 and leaves spending unknown. Invalid filters and offsets exit 2. Blocks and throttling exit 4,
network failures 5 and unexpected results 6. The offline fixture
trims metadata and three corporate rows from ACT Government under CC BY 4.0.

The ACT data portal’s robots.txt asks for one second between requests.
