# Source notes

- Primary owner: Australian Communications and Media Authority
- Primary source: https://www.acma.gov.au/check-if-gambling-operator-legal
- Data licence: CC BY 4.0 with exceptions. Australian Communications and Media Authority © Commonwealth of Australia.
- Declared outbound hosts: www.acma.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET reads the dated HTML table. The linked JSON omits trading
name qualifiers such as “not currently operational” on the 17 December 2026
page. Keep the visible table wording. The fixture contains its headers and
three corporate rows. ACMA listed seven entries with the same TAB hostname.

Require the visible update date to agree with dateModified. Reject future
timestamps and warn on updates older than 93 days as a precaution. ACMA gives no
row-level currency guarantee. No provider URLs are fetched. The page has
no stated overall count. Skip incomplete rows and reject broken tables and paging.
