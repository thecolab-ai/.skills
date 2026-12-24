# Source notes

- Primary owner: National Disability Insurance Agency
- Primary source: https://dataresearch.ndis.gov.au/reports-and-analyses/specialist-disability-accommodation-sda-data
- Data licence: CC BY 4.0 with exceptions. Commercial linking requires written permission.
- Declared outbound hosts: dataresearch.ndis.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The SDA Dwellings section links Enrolled and Future data and a rules
document. Each query downloads one file. The September 2026 page labels
both CSV but the Future link serves XLSX. Check the file format and
measure-specific headers. Use the first quarter block, matching the
page date and requiring a following historical block. Reject future
dates and dates over 183 days old by Australia/Sydney as a freshness check.

Check size against rounded published KB or MB within 3%. Check workbook
coordinates, date system and dimensions. No independent totals are
available to detect every missing row. Omit duplicate groups and unreadable
records. Identify up to 20 skipped source row numbers. A row without
a readable date makes the result partial even if it follows a historical
quarter. Only rows with the snapshot date count towards the row total.
Aggregation uses
only the dwelling count as specified in the rules. Entry year is omitted
because pipeline records include missing and implausible years.

Invalid filters and no match exit 2, missing time zone 3, blocked or limited
access 4, connection failures 5 and changed or stale data 6. The fixtures
are trimmed September 2026 extracts including a preceding-quarter row and
the original Excel date numbers. © National Disability Insurance Scheme
Agency 2013. See SKILL.md for terms.
