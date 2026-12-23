# Source notes

- Primary owner: Bureau of Infrastructure and Transport Research Economics
- Primary source: https://www.bitre.gov.au/resource/aviation/domestic-airfares
- Data licence: © Commonwealth of Australia, licence unconfirmed
- Declared outbound hosts: www.bitre.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Discover the monthly Fares for BI CSV on the release page. Check the
filename against its link label and last data month. Require a continuous
set of survey months and unique city pairs per month. Route counts vary,
especially in 2020. BITRE describes the top 70 routes but the December
2026 CSV has 69 that month and some earlier months have more than 70.
The page does not give a per-month control count.

Return only $Value. The separate $Real series uses CPI adjustments.
The Power BI dashboard can lag the download according to the publisher.

The fixture uses the release markup and CSV header with synthetic fare
rows. Run scripts/test_contract.py offline and scripts/smoke_test.py
to check the live release.
