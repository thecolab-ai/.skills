# Source notes

- Primary owner: Department for Housing and Urban Development, South Australia
- Primary source: https://data.sa.gov.au/data/dataset/metro-median-house-sales
- Data licence: CC BY 4.0
- Declared outbound hosts: data.sa.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the [DATA SA catalogue](https://data.sa.gov.au/data/api/3/action/package_show?id=metro-median-house-sales) then
the single workbook with the newest quarter in its title. Older quarters
can be modified later. There are no additional result pages. Check the
catalogue size and quarter against the download and its column headings.
Extract the two published pairs of figures without deriving changes.

`meta.latest_data` is the most recent reporting quarter. The local freshness
guard rejects a quarter ending in the future or over 135 days ago on the
Australia/Adelaide calendar (ACST or ACDT). Retrieval time is UTC.
Bad input exits 2, missing time zone 3, access blocks 4, network failures 5
and stale or inconsistent workbooks 6.

The CC BY 4.0 fixtures preserve two trimmed catalogue entries and four
Q3 2026 rows from the department's workbook with renumbered shared strings.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` to check the
fixture and one live suburb.
