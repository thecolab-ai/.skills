# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/interest-rates/
- Data licence: RBA Copyright and Disclaimer Notice and APRA copyright (see SKILL.md)
- Declared outbound hosts: www.rba.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The Housing and Business Rates table reports the period in its caption.
The RBA states publication five business days after month end. Do not infer
a reference month from that schedule. The local 60-day age warning uses
Australia/Sydney dates. At verification the page showed October 2026.

Require both headers, percent units, F6 and F7 groups, all nine rows and
the variable and fixed rate footnote. Keep the table's two displayed
decimals. The fixture retains the October table markup with whitespace
trimmed and all rates replaced by synthetic values.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live page and fixture checks. Exit 2 indicates invalid input, 3 missing time
zone data, 4 refusal or rate limiting, 5 network failure and 6 changed or
incomplete data. JSON errors have empty results.
