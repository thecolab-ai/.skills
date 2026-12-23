# Source notes

- Primary owner: Payments NZ
- Primary source: https://www.paymentsnz.co.nz/resources/industry-registers/bank-branch-register/
- Data licence: Copyright Payments NZ. Personal use only without written permission.
- Declared outbound hosts: www.paymentsnz.co.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Check the heading date against the CSV tile and reject future dates or
editions older than 62 days. Fetch the [CSV](https://www.paymentsnz.co.nz/resources/industry-registers/bank-branch-register/download/csv/)
once after this check. There is no independent record total on the page.
Validate the full header, row widths, final newline and unique six-digit
codes against bank and branch before filtering. Keep missing locations
unknown. Do not fetch any account data. The fixtures use the register
layout with synthetic records for personal-use restrictions.
