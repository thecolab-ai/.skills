# Source notes

- Primary owner: Work and Income, Ministry of Social Development
- Primary source: https://www.workandincome.govt.nz/eligibility/health-and-disability/medical-alarms
- Data licence: CC BY 4.0, credit the Ministry of Social Development (https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html)
- Declared outbound hosts: www.workandincome.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

One public HTML page, no key. [robots.txt](https://www.workandincome.govt.nz/robots.txt) has no exclusions for general agents.
Checked 2026-12-30: page updated 15 October 2026, four suppliers, eight price rows.

## Shape and traps

- The page has four tables: Disability Allowance income limits, supplier contacts, in-home prices and anywhere prices. Tables
  are recognised by their column headings, and the two price tables by the heading above them, never by position.
- Suppliers are joined by name with case, spacing and punctuation ignored. A supplier in only one of the tables is kept, with
  `null` for what is missing.
- Price cells carry stray non-breaking spaces. Only "$" with two decimals is read as a price.
- The page's date is the "Updated on" line at the bottom. It covers the whole page.
- Tables are not nested properly in the page's HTML, so rows are read from each table element on its own.
