# Source notes

- Primary owner: Australian Competition and Consumer Commission
- Primary source: https://www.accc.gov.au/public-registers/acquisitions-and-mergers-registers/acquisitions-register
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.accc.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the public register's GET filters for title or case number and check the
echoed filter and each linked case header. Require an exact case number
when supplied. The register may match “services” to “Service” or match
words separately, so a literal title substring check would lose results. Preserve leading zeros in case
numbers. Only card headings are used. Descriptions, contact information,
subscriptions, third-party submissions and suppressed details are excluded.

The site uses zero-based page parameters and 20 entries per page. For
multi-page results, use the last link to read the final page and derive
the total from its length. Return only the requested page. Reject inconsistent
links, short intermediate pages and repeated case numbers across sampled pages.
This cannot detect all changes between requests.

The fixture contains two reduced public ACCC card headers with minimal
surrounding markup. Source: Based on ACCC data © Commonwealth of Australia.
