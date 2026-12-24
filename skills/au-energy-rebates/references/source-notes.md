# Source notes

- Primary owner: Commonwealth of Australia
- Primary source: https://www.energy.gov.au/rebates
- Data licence: CC BY 4.0 unless otherwise noted. Excludes Commonwealth Coat of Arms and third-party material.
- Declared outbound hosts: www.energy.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public results selector offers 50 items per page. Request that size
then follow the numbered GET pages, checking the active label, first,
previous, next and last controls and all card counts. Reject duplicate
detail links or an unexpected pager. At verification there were four
pages with 50, 50, 50 and 15 listings. The site gives no independent
total. Pages can change during retrieval. Fail the query if any page
cannot be read. Filtering happens locally after all pages are read.

`meta.total` counts all listings, `returned` counts matches and
`paging_complete` confirms all advertised pages. `latest_data` is null
because the directory has no release date. No update cadence is stated.
The program label is sometimes empty. Preserve that as null alongside
the required title, summary and link. A location can include all eight
jurisdictions. Return an error if no listing matches.

JSON uses `scripts/provenance.py`. Use `scripts/test_contract.py` offline
and `scripts/smoke_test.py` for one complete directory lookup.

Energy.gov.au robots.txt excludes /search/ and blocks named crawlers including GPTBot and ClaudeBot sitewide. Check permission before use.
