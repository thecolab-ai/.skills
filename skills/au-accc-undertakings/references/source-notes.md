# Source notes

- Primary owner: Australian Competition and Consumer Commission
- Primary source: https://www.accc.gov.au/public-registers/undertakings-registers/section-87b-undertakings-register
- Data licence: CC BY 4.0 with exceptions. Based on ACCC data © Commonwealth of Australia.
- Declared outbound hosts: www.accc.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The register links to the ACCC browse-public-registers view. GET that view
with f[0] set to type:acccgov_undertaking and f[1] set to
acccgov_undertaking_type:509. The site uses zero-based pages of 20.
Require both echoed facets, the query, displayed range and distinct card URLs.
Read individual entries by canonical URL and require the s.87B type.
The reference number inside a trader record belongs to that trader.
Only return the reference in the register fields before the trader block.

Dates and attachment panels may be missing, even on a variation. Do not
substitute a document title or end date for a missing undertaking date.
Historical records remain useful regardless of age. Entries change as
published, with no guaranteed update interval. A block, missing results or
an unrecognised layout yields an error. Re-run a search if pages shift.

Based on ACCC data © Commonwealth of Australia. The fixtures trim public
register markup and omit the narrative and trader records. See the
[reuse conditions](https://www.accc.gov.au/about-us/using-our-website/disclaimer-and-copyright)
and the robots.txt restriction on faceted searches in SKILL.md.
