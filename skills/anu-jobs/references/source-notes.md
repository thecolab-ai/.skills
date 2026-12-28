# Source notes

- Primary owner: The Australian National University
- Primary source: https://jobs.anu.edu.au/jobs/search
- Data licence: ANU copyright, personal non-commercial use only
- Declared outbound hosts: jobs.anu.edu.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

GET the rolling public list and numbered pages. Check ranges, totals,
navigation links, card counts and distinct job URLs. Count unreadable cards
towards page ranges and identify them by position and slug when possible.
Reject inconsistent paging, more than ten pages or a title miss with
unreadable cards. A redirect to page 1 must have a populated range starting
at 1. Listings can move during the scan. The
[robots file](https://jobs.anu.edu.au/robots.txt) specifies a five-second
crawl delay and disallows query searches and API paths. Neither is used.
The [copyright statement](https://www.anu.edu.au/copyright) applies.

The job heading links to a public page under /jobs/. Check the canonical URL
and JobPosting title. Read only short, individually labelled classification,
salary and terms lines from the opening paragraph. Duplicate labels or
unrecognised markup leave the value unknown. Use datePosted for the posting timestamp. The visible
closing label can be January even when validThrough says March. The Talent
Register had validThrough but no closing label on 23 December 2026. Preserve
that uncertainty. Fixtures use simplified markup with factual values from
requisition 564181, including its Washington location and AEDT closing time.

No saved results. Bad inputs or unmatched titles on a populated board exit 2, missing timezone
data 3, access or rate limits 4, network failures 5 and unverifiable pages 6.

A verified empty listing exits 0. No jobs listed. Confirm vacancies with ANU.

The trimmed empty results block in `empty.html` came from page 3 on 26 December
2026, beyond the 57 ads on pages 1 and 2. Only that explicit message on the
first page can establish an empty board. On a promised next page it is an error.
