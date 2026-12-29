# Source notes

- Primary owner: NSW Food Authority
- Primary source: https://www.foodauthority.nsw.gov.au/offences/prosecutions
- Data licence: NSW Food Authority attribution required. See https://www.foodauthority.nsw.gov.au/copyright
- Declared outbound hosts: www.foodauthority.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

GET the unfiltered public register. Require the prosecution heading,
empty title search, one complete six-column table and no pagination.
Check each field identifier before reading it. Skip all positions sharing
a repeated prosecution link and mark the page partial. Keep raw date and decision
wording with whitespace normalised. The register gives no refresh timestamp.
The page metadata describes the enclosing page, not the current listings.
Entries can change or disappear. No-match, network and schema failures
are distinct. An Australian connection worked when overseas requests failed.

The trimmed register fixture removes defendant and address values.
Includes material © State of New South Wales through the NSW Food Authority,
sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.

Robots.txt excludes /search/ from crawling. This lookup reads the public register directly.

A missed match with skipped records exits 6.
