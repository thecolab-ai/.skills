# Source notes

- Primary owner: Aged Care Quality and Safety Commission
- Primary source: https://www.agedcarequality.gov.au/media/102211
- Data licence: Default terms allow personal or internal use only, no commercial use or supply to others. https://www.agedcarequality.gov.au/copyright
- Declared outbound hosts: www.agedcarequality.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Read one XLSX download linked by the register page. Reject future Index compilation dates and warn after seven days using Sydney dates. The workbook
does not specify a time zone. Numeric day serials use Excel's 1900 system.

Scan all provider and notice rows, requiring unique provider ABNs and matching
entity names when attaching notices. Skip both sides of duplicate provider
ABNs and report invalid rows separately. Row counts include skipped rows.
A valid registration can survive a malformed notice. Columns I to K of
Provider Details identify the provider locality. Restore the leading zero on
three-digit postcodes from column K. The separate full address can disagree.
Reject redirects, missing sheets and header-only
provider tables. A valid provider row remains usable if the notice sheet has
only its expected headings. Treat notices as unknown in that case. As of
23 December 2026 the workbook had 2,225 providers and five notices. The separate
web finder can have different counts. Keep source spelling and missing notice
status. The fixture contains format fragments only. Test entities are synthetic.

The Commission’s robots.txt does not exclude this workbook or set a crawl delay.
