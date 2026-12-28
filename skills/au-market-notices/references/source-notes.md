# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/Market_Notice/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

Read the directory in full, then fetch up to two individual files.
The service posts notices as they arise. Directory modification times can
change on an older document. Sort instead by YYYYMMDD in the filename and
then ID. `latest_data` is the maximum file date in the directory. Reject a
future date and warn after two AEST calendar days. Preserve issue date
and creation timestamp separately. A notice can cite earlier documents.
The reader does not follow instructions or references in notice text.
It extracts explicit numbers after “Market Notice” and simple lists after
“Market Notices”. Check the full reason for other citation formats.

`total` is the listed file count and `returned` counts notices read.
`paging_finished` means no next page for this query, including single-ID
queries. `partial` flags a subset of the directory. The directory rolls, so
old IDs can disappear. A malformed notice on a two-file page is counted
in `skipped` and named in `skipped_ids` if its neighbour is valid.
The cursor advances past both files. Unknown IDs, unexpected links,
redirects, outage pages and selections with no usable files fail. Use
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live page. JSON uses `scripts/provenance.py`.

An empty directory must carry the NEMWeb market notice heading.
Market conditions remain unknown. Incomplete or paginated directories exit with error 6.
