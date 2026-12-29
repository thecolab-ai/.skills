# Source notes

- Primary owner: Australian Electoral Commission
- Primary source: https://transparency.aec.gov.au/Download
- Data licence: https://www.aec.gov.au/footer/Copyright.htm CC BY 4.0 except third-party and other excluded material
- Declared outbound hosts: transparency.aec.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Fetch the Transparency Register's
[annual ZIP](https://transparency.aec.gov.au/Download/AllAnnualData)
once per invocation. Read only Party Returns.csv in memory. Require the
complete seven-column header, consecutive financial years and whole-dollar
amounts. Isolated invalid records are reported with CSV row, year and
name where available. Each year between the first and last readable returns
must appear explicitly in the CSV. A broken archive, header, unexplained year gap or
wholly unreadable file fails. Preserve separate party and branch returns and the original year
spelling. Older records use four digits after the hyphen.

The [AEC release](https://www.aec.gov.au/media/2026/02-02.htm) explains the
2024-25 reporting period and outstanding returns. Compare declared totals
with the [Australian Greens](https://transparency.aec.gov.au/AnnualPoliticalParty/ReturnDetail?returnId=82948)
and [Liberal Party of Australia](https://transparency.aec.gov.au/AnnualPoliticalParty/ReturnDetail?returnId=83679)
records. Detailed receipts cover different amounts. Archive timestamps
are not filing dates.

The fixture selects four 2024-25 rows from the Australian Electoral
Commission export. See [copyright](https://www.aec.gov.au/footer/Copyright.htm).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

A complete archive with only the expected CSV header exits 0. Filing status and year coverage remain unknown. A filter that misses in a populated file still exits 2.
