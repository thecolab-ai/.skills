# Source notes

- Primary owner: The Cabinet Office, New South Wales
- Primary source: https://boards.nsw.gov.au/
- Data licence: © State of New South Wales The Cabinet Office. CC BY 4.0 with exceptions.
- Declared outbound hosts: boards.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

GET the homepage, then the advertised /home?start= offsets. Check each range, total and
card count. Stop with an error on duplicate URLs, an incomplete sequence or over ten pages.
Successive pages may change during retrieval. No detail pages are fetched by the script.

On 23 December 2026, 12 advertisements spanned two pages. Detail notices 1685 and 1695
confirmed the list dates. Ads 1695 and 1696 shared a title and deadline across the page break.
Fixtures trim and repaginate those three ads, omitting descriptions and contact information.
On 27 December the two list-card excerpts (`nsw-list-item__copy`) distinguished up to
three positions from up to two. The CLI keeps that text as supplied, with HTML and
spacing cleaned. Agency and interest filters use the labelled fields on each card.
© State of New South Wales The Cabinet Office. [Copyright and exclusions](https://boards.nsw.gov.au/copyright).

On 26 December 2026 the public GET /?keywords=zzqnonexistentvacancy
returned the explicit no-vacancies alert in tests/fixtures/empty.html.
Only accept that alert on the first unfiltered register page. The live
/home?start=10 link redirected to /?start=10 and returned ads 11–12.
