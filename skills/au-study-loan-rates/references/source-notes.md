# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://www.ato.gov.au/tax-rates-and-codes/study-and-training-loan-minimum-repayment-income-and-rates
- Data licence: Australian Taxation Office copyright notice (see SKILL.md)
- Declared outbound hosts: www.ato.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Both ATO pages linked in SKILL.md change over time. At verification the
repayment tables covered 2020–21 through 2026–27 and indexation covered
2013 through 2026. A page may be updated before the applicable June or July.
Return published periods only. Do not extrapolate.

Require two columns and unbroken income bands for the selected schedule.
Check the formula threshold against the preceding upper limit. For
indexation, require a continuous year series and keep previous rates in
parentheses. Fixtures retain ATO date fields, loan types, rule excerpts,
two repayment schedules and the indexation table, with spaces trimmed.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixtures
and one live lookup per page. Exit 2 means invalid input or year absent,
3 missing time zone data, 4 refusal or throttling, 5 network failure and
6 changed or incomplete ATO data. JSON errors have empty results.
