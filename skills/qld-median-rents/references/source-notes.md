# Source notes

- Primary owner: Residential Tenancies Authority, Queensland
- Primary source: https://www.rta.qld.gov.au/forms-resources/rta-data-releases/median-rents-quarterly-data
- Data licence: CC BY 4.0
- Declared outbound hosts: www.rta.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The RTA publishes a [single workbook](https://www.rta.qld.gov.au/sites/default/files/2023-04/rta-bond-statistics.xlsx).
The path date is unrelated to the reporting period. There is no paging.
The CLI checks the Contents sheet against the rightmost month and year on
both postcode sheets. It joins by postcode and dwelling. A missing cell
reference fails validation, while an explicit blank is unknown.

The workbook must have been updated between quarter end and today. The local
age limit of 135 days allows a quarter plus publication time. It does not
guarantee the next release has arrived. Inputs absent from the workbook exit
2. Blocks exit 4, network failures 5 and invalid or stale data 6.

The XML fixtures retain postcode 4000, the relevant headers and the contents
rows from the September 2026 release with shared strings renumbered.
© The State of Queensland (Residential Tenancies Authority) 2026, CC BY 4.0.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
postcode after the fixture checks.
