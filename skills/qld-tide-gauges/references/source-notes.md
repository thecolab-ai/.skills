# Source notes

- Primary owner: Queensland Government
- Primary source: https://apps.des.qld.gov.au/data-sets/storm-tides/stdtide-7dayopdata.csv
- Data licence: CC BY 4.0
- Declared outbound hosts: apps.des.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The rolling CSV has a file issue time and ten-minute rows grouped by site.
The CLI checks epoch seconds against Queensland local timestamps and
requires matching time ranges and continuous intervals. It reads a single
unpaged file and filters locally. file_sites counts identifiers in this
download. A site omitted entirely by the publisher cannot be detected.

latest_data refers to the latest interval, including prediction-only rows.
file_start bounds the search for the latest measured level. The observed
-99.000 sentinel means unavailable. Ordinary negative residuals and levels
are retained. The source does not label units or datum in the CSV header.

Run scripts/test_contract.py for offline cases and scripts/smoke_test.py for
a single live download with Python 3. Unknown identifiers exit 2, blocks
and rate limits 4, network failures 5 and inconsistent files 6.
