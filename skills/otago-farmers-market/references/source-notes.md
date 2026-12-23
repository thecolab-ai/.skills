# Source notes

- Primary owner: Otago Farmers Market Trust
- Primary source: https://otagofarmersmarket.org.nz/vendors
- Data licence: No open data licence found. Check with the Trust before reuse.
- Declared outbound hosts: otagofarmersmarket.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the filter checkboxes and labels on /vendors each time. The directory's
own vendor.js calls GET /vendors/filterVendors?tags=ID. The public page at
/vendors?tags=ID shows the same results. No credentials or local cache.
PaginationLinks.Total counts pages. Check navigation offsets in steps of nine,
active page and distinct profile paths. Stop with an error on inconsistent
counts or more than 12 pages. The directory gives no independent profile total.
Only names and profile URLs are extracted. Fixtures trim the controls and a
single JSON card, substituting a fictional vendor.

JSON meta.total counts returned labels or profiles. paging_complete refers
to the selected directory query. Pages may change during retrieval. No
publication timestamp or update cadence was found, so data_date is null.
The [terms](https://otagofarmersmarket.org.nz/information/terms-and-conditions)
cover trade, with no directory reuse grant found.

Exit 2 for unknown labels or bad input, 4 for blocks or rate limits, 5 for
network failures, 6 for unverifiable or empty responses. JSON failures include
an error object and no results, even if an earlier page succeeded.
