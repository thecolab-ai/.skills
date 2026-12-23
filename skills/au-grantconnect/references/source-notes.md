# Source notes

- Primary owner: Australian Government Department of Finance
- Primary source: https://www.grants.gov.au/Go/List
- Data licence: CC BY 3.0 AU with exceptions
- Declared outbound hosts: www.grants.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public Current Grant Opportunity List accepts a GET with GoId or Keyword and KeywordTypeSearch=AllWord. A keyword alone can produce HTTP 500. The page parameter starts at 1. Check the echoed inputs, displayed range, total and next link against the returned articles. The GO ID links to the detail page. The source shortens descriptions in the list, so omit them.

No publication cadence or list timestamp is shown. On 23 December 2026 the site announced an outage from 5 pm AEDT on 24 December 2026 to 5 pm AEDT on 3 January 2027. Treat a maintenance response as unavailable. Never reuse a previous result to infer current availability.

The samples trim the GO8789 search and the last page for health to public list fields. Credit GrantConnect, Australian Government Department of Finance under [section 5](https://www.grants.gov.au/infolinks/termsofuse). Preserve exceptions for the Commonwealth Coat of Arms and other rights holders.
