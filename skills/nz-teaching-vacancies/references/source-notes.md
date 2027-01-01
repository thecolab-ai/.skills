# Vacancy search and detail pages

- Primary source: https://gazette.education.govt.nz/vacancies
- Authentication: none
- Last verified: 2026-12-27

Read the rendered vacancy results in the public HTML. Check the echoed
filters, match count, active page and distinct references. Use the result
count, since the introductory count is nationwide. Date labels are printed
without a year. No update cadence is assumed.

The Gazette echoes hours and employment type together in `position`.
Confirm those and remote status against the printed tags. Sector filtering
relies on the Gazette's echoed filter because cards can omit the sector.
Normalise keyword apostrophes and dashes before sending the search.

For a reference, compare the JobPosting identifier, URL, title and
organisation with the visible page and request. Convert datePosted and
validThrough to Pacific/Auckland and compare to the printed dates and clock.
The fixtures preserve markup and date formats with synthetic listings.

Bad input, missing detail or a page past the end exits 2, refusals and rate limits 4,
network errors 5 and incomplete, mismatched or changed responses 6.

A confirmed zero on page one exits 0 even with search filters. An unverified response exits 6.
