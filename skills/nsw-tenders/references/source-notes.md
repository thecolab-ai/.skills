# Source notes

- Primary owner: NSW Treasury
- Primary source: https://buy.nsw.gov.au/opportunity/search/
- Data licence: State of New South Wales, NSW Treasury. For current information go to buy.nsw. See terms and copyright exceptions.
- Declared outbound hosts: buy.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one HTML page by GET. The search uses query and page. Confirm the echoed
query and the displayed result range. The heading gives a site-wide count even
on filtered pages. Use the filtered range above the cards. The final page can
include /scheme/ links with a Type field instead of Opportunity type.

Keep the raw closing text and the public listing summary where present.
A description can explain a keyword match absent from the title. Validate
the page range before skipping individual malformed or elapsed cards.
Use the reference, title or result position to identify each omission.
Keep the source range for pagination. Do not fetch tender files, contacts or responses.
No independent publication timestamp is available in these cards. At verification
the site returned empty HTTP responses on some connections and usable results
from Australia. Blank pages also occurred in Australia. Stop on a refusal.

The fixture retains short layout fragments with example IDs and labels. It
omits listing content and contact information. The robots.txt /search rule
is for a different path.

On 26 December 2026 the [empty search](https://buy.nsw.gov.au/opportunity/search/?query=zzzxqnomatch789)
returned a styled heading, an empty card list and two empty navigation
bars. The reduced empty.html fixture keeps the echoed query and results
area. Check both navigation bars for links. A zero range alone is unverified.
