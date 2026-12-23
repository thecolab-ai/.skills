# Source notes

- Primary owner: RealNZ
- Primary source: https://www.realnz.com/en/experiences/transport/stewart-island-ferry-services/
- Data licence: RealNZ website terms. No open licence identified.
- Declared outbound hosts: www.realnz.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads the timetable panel, terminal names, luggage limit and
ferry check-in FAQ. The page has a separate rule for cruises and tours.
Keep the ferry sentences only. No known refresh interval or cache.
Require the three date headings in order and both ports for each period.
The last two headings are open-ended. Mark past explicit end dates and
future starts against the local NZ day. Coverage remains partial.

A bad port exits 2, missing local time zone data 3, access refusal 4,
network failure 5 and changed or incomplete page 6. Treat failures as
unknown. The trimmed HTML fixture replaces times, dates, locations and
rule details with test values. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live check.
