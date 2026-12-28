# Source notes

- Primary owner: Australian Pesticides and Veterinary Medicines Authority
- Primary source: https://www.apvma.gov.au/regulation/recalls/agvet-chemical-recalls
- Data licence: APVMA default terms, personal non-commercial use only.
- Declared outbound hosts: www.apvma.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the HTML once. Check all year tables between the list and Past recalls
before applying filters. The index has no independent total. Check year
order, headers, five non-empty cells, distinct APVMA notice links and
absence of pagination. Accept root-relative links and absolute HTTPS links
only on www.apvma.gov.au, including a matching appendix link. Withhold
unverified rows and all copies of duplicate notice links. Preserve the printed text of batch cells including
references to appendices, with whitespace normalised. Do not fetch details.

The 2026 table has a three-digit publication year on one entry. Report it
as unknown without reconstructing the date. Skip rows with other malformed dates
or dates outside the table year or after the review date. The source does
not promise a refresh interval. Warn on reviews over 90 days old and reject future reviews by Canberra date (Australia/Sydney,
including daylight saving). meta.latest_data is the content review date.

Fixtures use the trimmed table structure and invented products, links,
identifiers and batches. Run `python3 scripts/test_contract.py` offline and
`python3 scripts/smoke_test.py` for one live read. The CLI uses
scripts/provenance.py. Exit 2 covers invalid filters and no match in a populated index, 3 missing
time zone data, 4 blocked requests, 5 network failures and 6 unverifiable data.

If a filter finds no match and any records were skipped, the command exits 6.
An intact year table with no rows is reported in the notice. Other years remain searchable. Recall status remains unknown.
