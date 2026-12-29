# Source notes

- Primary owner: NSW Government
- Primary source: https://www.nsw.gov.au/business-and-economy/licences-and-credentials/becoming-a-property-agent/property-and-stock-agents-fees
- Data licence: CC BY 4.0 with exceptions in SKILL.md
- Declared outbound hosts: www.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public page contains 13 tables. Match section, transaction, ordered columns and term before returning a row. A conflicting duplicate within a table withholds both values. The fixture retains the fee tables and terms, trimming navigation and formatting.

The visible Last updated date supplies latest_data. The separate page_modified field comes from dateModified. Check the stated July–June financial year in Australia/Sydney time. The 2026–27 table lists three-year Class 2 restoration as $1,486 or $1,198 online. These are the source figures, even where an online discount seems unusual.

JSON via scripts/provenance.py gives the visible row total before filtering, the returned count, skipped rows and missing expected items. Invalid filters or no match exit 2, missing timezone 3, blocked requests 4, network failures 5 and unverifiable schedules or no verified matches on a partial page 6.

The NSW Government’s robots.txt excludes /search/ and /search? paths, which this lookup does not use.
