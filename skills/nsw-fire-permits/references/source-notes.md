# Source notes

- Primary owner: NSW Rural Fire Service
- Primary source: https://www.rfs.nsw.gov.au/fire-information/bush-fire-danger-period
- Data licence: RFS website copyright and disclaimer
- Declared outbound hosts: www.rfs.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads the council-permit-table and checks the scope and suspension
wording before parsing. Check 129 distinct labels, column headings and
agreement of each flag with its CSS class. All live flags were Yes on the
verification date. A No row is tested synthetically. An isolated missing or
conflicting flag is excluded and identified. A broken table, duplicate label
or changed scope fails verification. No source table data is bundled because
of the disclaimer.

After normalising punctuation and accents, try the full label first. For
unique alternative matches ignore a final Council, City, Regional or Shire
and an initial City of. If a label is unreadable, only verified exact
matches are safe because the missing name could match the shorter query.
This lookup never infers a council from an address.

Use the date part of DCTERMS.date.modified. The field has no explicit
offset. Assume Sydney calendar dates and reject future dates and warn for a page
over 190 days old to avoid reusing a previous half-year's information.
That cutoff is a local check. The site gives no per-row change times.
Counts cover the single published table before and after the filter.

NSW RFS robots.txt excludes search, /funnelback and /static-feeds while leaving the bush fire danger period page accessible.
