# Vacancy search and detail pages

- Primary source: https://gazette.education.govt.nz/vacancies
- Authentication: none
- Last verified: 2026-12-23

Read the rendered vacancy results in the public HTML. Check the echoed
filters, match count, active page and distinct references. Use the result
count, since the introductory count is nationwide. Date labels are printed
without a year. No update cadence is assumed.

For a reference, compare the JobPosting identifier, URL, title and
organisation with the visible page and request. Convert datePosted and
validThrough to Pacific/Auckland and compare to the printed dates and clock.
The fixtures preserve markup and date formats with synthetic listings.

Bad input, missing listings or no match exit 2, refusals and rate limits 4,
network errors 5 and incomplete, mismatched or changed responses 6.
