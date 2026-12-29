# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://www.ato.gov.au/tax-rates-and-codes/division-7a-benchmark-interest-rate
- CLI table URL: https://www.ato.gov.au/tax-rates-and-codes/division-7a---benchmark-interest-rate
- Data licence: © Australian Taxation Office for the Commonwealth of Australia. Reuse permitted without implied endorsement.
- Declared outbound hosts: www.ato.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the single public table. Its caption defines the expected inclusive
range, descending years identify each reference, and its last year cannot
exceed the current Australian income year by the Sydney date. A missing
annual update after 1 July carries a warning. Individual unreadable or struck rates
or references are omitted and identified. A request for such a year fails.

The fixture trims the update date, scope and table from the ATO page
and normalises whitespace. No login, pagination or calculator is used.

ATO robots.txt excludes utility paths and specific downloads but allows the public tax tables used here.
