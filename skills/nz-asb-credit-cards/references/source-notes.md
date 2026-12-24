# Source notes

- Primary owner: ASB Bank Limited
- Primary source: https://www.asb.co.nz/credit-cards
- Data licence: ASB Bank Limited, no open licence identified
- Declared outbound hosts: www.asb.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for the personal card comparison. The four product lists
show annual fees and standard purchase rates. Count a zero account fee as
zero annual card fee only with the explicit no-annual-fee statement.
Check the Flex exception in the cash advance footnote against the combined
purchase and cash rate in that card’s list. Require each heading to match
its ASB product link. Any change in the set of cards requires review.

No effective date or update schedule is given. Do not use promotion dates,
hidden default values on the dynamic fee page or retrieval time as proxies.
Exit 2 for invalid options, 4 for blocks or throttling, 5 for other fetch
errors and 6 for unverifiable data. Fixtures trim the product layout, alter
prices and omit advertising, branding and application links.

[www.asb.co.nz robots.txt](https://www.asb.co.nz/robots.txt)
disallows automated access sitewide for many named scrapers and clients,
including Python-urllib, httplib, `*Fetch*` and Wget. This skill uses urllib
through nzfetch. Check that your use is permitted before running it.
