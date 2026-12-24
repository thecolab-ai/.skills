# Source notes

- Primary owner: Bureau of Infrastructure and Transport Research Economics
- Primary source: https://www.bitre.gov.au/resource/aviation/airport-traffic-data
- Data licence: © Commonwealth of Australia, licence unconfirmed
- Declared outbound hosts: www.bitre.gov.au, www.infrastructure.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Resolve the monthly top 20 XLSX link from the index. The annual workbooks
and the archive ending July 2013 cover different series. Check both sheet
periods against the monthly link label, release date and each other.
Read stored XML values only. Compare the two sets of airport months,
check counts and reconcile both axes of the selected month's totals.

International traffic uses uplift/discharge. Domestic figures use that
method where available and otherwise count passengers on board per stage.
See the workbook Notes for exclusions and changes from July 2011. The
July 2026 workbook uses the 2025 calendar year for selection.

The fixture keeps index markup and column labels with synthetic counts.
No workbook rows are bundled. The infrastructure department host is
listed for the copyright link only. Run scripts/test_contract.py offline
and scripts/smoke_test.py for a live download.
