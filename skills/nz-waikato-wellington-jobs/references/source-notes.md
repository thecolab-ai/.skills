# Source notes

- Primary owners: University of Waikato and Victoria University of Wellington
- Waikato: https://elhs.fa.ap1.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/jobs
- Wellington: https://ejye.fa.ap1.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/jobs
- Access mode: public-api
- Declared outbound hosts: elhs.fa.ap1.oraclecloud.com, ejye.fa.ap1.oraclecloud.com
- Authentication: none
- Last verified: 2026-12-27

Read each board's public Oracle Candidate Experience job search feed.
Waikato uses CX on elhs and Wellington uses CX_1 on ejye. The outer
response contains one item. Its nested requisition list has its own
offset, limit and total. Retrieve all pages in groups of 25, capped
at 500 listings. Check the site, page size and stable count. Apply
filters locally. Repeated job IDs are ambiguous and skipped. A live board
may change during retrieval. Unknown paging coverage fails the lookup.

The list supplies PrimaryLocation, ShortDescriptionStr (summary) and
WorkplaceType. Blank values for the latter two become null. Common email
and NZ phone patterns are masked in summaries. Damaged optional fields
become null and are reported separately from skipped listings. Keyword
search also flags absent fields. It retains matches in verified fields
and cannot confirm a miss when a search field is damaged or absent.
It does not fetch full ad text.

For a listed ID, check the public detail against the board's job
number, title and location. Keep date-only values distinct from external
timestamps. Updates follow employer postings. The newest verified list
posting date goes in latest_data even when filtering. Old posts can
remain listed. Skip past end dates and reject expired detail timestamps.

The fixture keeps a trimmed response shape and dates with substituted
titles and job IDs. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live Wellington check. Exit 2 means invalid
input or no local match on a populated board, 4 blocked or limited, 5 network failure and
6 unverifiable data including no match with skipped records or incomplete
search fields. A verified zero exits 0.
