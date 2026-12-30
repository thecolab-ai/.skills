# Source notes

- Primary owner: City of Ballarat
- Primary source: https://data.ballarat.vic.gov.au/explore/dataset/council-resolutions/
- Data licence: CC BY 3.0 Australia
- Declared outbound hosts: data.ballarat.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The City describes this as an automatically updated record from past
[meeting minutes](https://www.ballarat.vic.gov.au/city/about-us/council-meetings).
It gives no fixed publication interval. The
[metadata](https://data.ballarat.vic.gov.au/api/explore/v2.1/catalog/datasets/council-resolutions)
supplies the licence, modification timestamp (`latest_data`) and record count.
The [portal terms page](https://data.ballarat.vic.gov.au/terms/terms-and-conditions/)
says domain terms have not been defined.

The CLI checks the count against the complete unpaged JSON export of seven
columns before local filtering. It preserves the register's mover, seconder
and responsible officer text, including abbreviations and multiple names.
Published null role values are common and do not count as incomplete
resolutions. An absent key or malformed role value becomes null and marks
the result partial. `role_issue_positions` lists the affected one-based
export positions once per retained row.
The most recent verified meeting is
`latest_meeting`. Rows with invalid core fields, future meeting dates relative
to the snapshot, or neither a number nor a dated topic are skipped. The
export includes unattached text fragments. Do not join them to nearby rows.

Exit 2 covers invalid filters and no match, 3 missing time zone data,
4 blocking or rate limits, 5 network failure and 6 changed or incomplete
source data. The offline fixture selects three City of Ballarat records
under the same licence. The smoke check reads one historical meeting.

Ballarat robots.txt disallows /api/, including the export endpoint. Check that your use is permitted.

The JSON export with the test filter `resolution_number = "ZZZZ99999999"`
returned the empty array in empty.json. The corresponding records query
reported total_count 0. The CLI uses the full export and requires a matching
zero register count in dataset metadata before reporting none. No match in a populated file exits 2, or 6 if skipped rows could match.
