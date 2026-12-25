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
Verify headings, date bands, expected class counts and fee formats. An early or expired
schedule carries a warning. Missing explanations or unreadable fees give nulls and warnings. Changed headings or no readable dollar amounts fail. Network and
access errors are explicit. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live Whangārei check.

The council robots.txt files checked for Upper Hutt, Whangārei and Horowhenua exclude other paths and set no delay for these fee pages.
