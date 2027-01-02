# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/research-and-development/tax-incentive/contractors-certifiers-approved-research-providers-and-rdti-credit-recipients/approved-research-providers/list
- Second page: https://www.ird.govt.nz/research-and-development/tax-incentive/contractors-certifiers-approved-research-providers-and-rdti-credit-recipients/certifiers/approved-certifiers-list
- Data licence: Crown copyright, CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30
- `robots.txt` disallows only `/temp`, `/sitecore` and `/app_data`. The
  [security conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/security) ban automated
  tools on *authenticated* online services. These pages are public.

## What was there on 2026-12-30

- Providers: 191, page last updated 13 November 2026. Each has a research area. 176 have a web address.
- Certifiers: 11 (9 approved, 2 ceased), page last updated 6 January 2025.
- IRD says both lists are "regularly updated". Each is one page with no paging.

## Page quirks

- Entries are an `h3` and the elements after it, inside `div.accordion-content` for each letter.
  One `h3` under L is empty with nothing below it. It is ignored.
- The area label varies: "Main research area - ", "... area: ", "... area – ", "Main research - ", or none.
- A few links are broken: an address with an email in it, an email without its colon, a link into IRD's
  own page editor. Only usable web addresses are returned. If the link is broken but the page shows the
  address, the shown text is returned, without `https://`.
- Both PKF firms have a hidden `datetime` value of 2020-11-18 that contradicts the approval and cease dates
  shown. **The shown date is used.**
- "Same as registered name" is returned as the registered name.
- Email addresses are encoded in the page. They are not decoded or returned.
- Some providers are people trading in their own name. The register's name and area are returned, no contacts.

## Failures

Exit 2 bad argument, 4 blocked or rate limited, 5 no answer, 6 page moved, cut off or changed (including
fewer than 50 providers). An entry that cannot be read is counted and named in `meta.skipped`, and the rest
is still returned.

The fixtures are the main content of both pages without email addresses. The provider page is cut to 19
organisations and one empty heading, with made-up addresses in two broken links.
