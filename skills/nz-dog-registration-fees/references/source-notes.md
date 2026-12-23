# Registration schedules

- Authentication: none
- Last verified: 2026-12-23

One public HTML GET per lookup, no login, cache or pagination.
Use the named council and link for attribution. See SKILL.md for the personal,
non-commercial use limitations. Fixtures retain trimmed table structures with
synthetic amounts and example text.

- https://www.upperhutt.govt.nz/council/fees-and-charges/Animal-management
- https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Animal-Fees
- https://www.horowhenua.govt.nz/Services/Home-Property/Dogs-Animals/Dog-Renewal-Registration

Upper Hutt and Whangārei put registration first. Horowhenua puts it after a
payment details table. Only read the registration table and fee conditions.
Verify headings, date bands, expected class counts and fee formats. A stale
schedule, missing fields or a new format means unknown charges. Network and
access errors are explicit. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live Whangārei check.
