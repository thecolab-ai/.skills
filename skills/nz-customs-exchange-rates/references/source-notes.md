# Source and date selection

The [New Zealand Customs Service page](https://www.customs.govt.nz/business/import/customs-rates-of-exchange)
renders both fortnights in a single HTML table. Customs says it publishes
rates 11 days in advance. Use the date spans in the headers. The downloadable
XML labels the second column as future even when that period has started.

The parser requires consecutive 14-day ranges, unique codes, positive rates
and the same countries as the page's country selector. The retrieved page
must include today's NZ date even when the query specifies another day.
The fixture retains three rows and their selector options from the table
covering 7 December 2026 through 3 January 2027, with whitespace trimmed.

- Authentication: none
- Last verified: 2026-12-23
