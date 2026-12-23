# Source notes

- Primary owner: Data.gov.au
- Primary source: https://data.gov.au/data/api/3/action/package_search
- Data licence: Varies by dataset. Check the Terms of Use in SKILL.md.
- Declared outbound hosts: data.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The CKAN action uses q, rows and start. It returns a result count and
the matching packages with resource metadata embedded. This skill constructs
links to the portal from dataset names and resource identifiers. It omits
contact fields, free-text descriptions and external download URLs.

No matches or an offset past the last match exits 2, as do invalid inputs.
Blocks and rate limits exit 4, network failures 5 and malformed data 6.
A 4 MB response cap bounds large records. Reduce the limit for large searches.
Package and resource counts must match the response before the preview is cut.
A catalogue update can follow a harvest of an older dataset.
