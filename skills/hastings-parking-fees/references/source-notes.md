# Source notes

- Primary owner: Hastings District Council
- Primary source: https://www.hastingsdc.govt.nz/services/parking/fees-and-costs/
- Data licence: © Hastings District Council. Reproduction restricted to browser and printed viewing.
- Declared outbound hosts: www.hastingsdc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public table supplies the approval period, tax basis and warning
about incomplete offence coverage. latest_data is the last approved day.
Update frequency unknown. No cache or page navigation.

Most amount rows omit their opening tr. Split at closing tr tags and
verify the two cells together. Keep repeated offence codes separate.
An “Any other time” charge depends on the immediately preceding weight
and weekday range. A damaged parent leaves both charges unverified.

Fixtures retain the table layout with substitute fees, codes and labels.
Run scripts/test_contract.py offline and scripts/smoke_test.py live.
Exit 2 indicates bad input or no match, 4 blocked or limited access,
5 network failure and 6 unverifiable data.
