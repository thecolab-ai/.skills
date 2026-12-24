# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GBB/GasBBShortTermCapacityOutlookFuture.CSV
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read one CSV. Require the same facility IDs, capacity types, directions and
route endpoint IDs on each of the first seven days. The source also has
later days with uneven coverage. file_rows counts the full file, total
counts only the seven-day outlook, returned counts matching rows.
paging_complete indicates one file read. No external roster or submission
count verifies whether every possible facility is present.

Expect the first gas date to be today in AEST or yesterday before
06:00 AEST during rollover. latest_data is the last outlook date.
LastUpdated may be much older than the gas date. The 48-hour flag is a
client warning. Fail if no recent submissions exist across the whole
window. See the [Gas Bulletin Board reports guide](https://www.aemo.com.au/-/media/files/gas/natural_gas_services_bulletin_board/site-content/gbb-documents/guides-and-procedures/guide-to-gas-bulletin-board-reports.pdf).
The fixture preserves one day for four sites and tests extend the gas
dates synthetically without changing submission timestamps.
