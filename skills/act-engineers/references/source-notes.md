# Source notes

- Authentication: none
- Last verified: 2026-12-23
- Primary source: https://www.data.act.gov.au/d/piuu-cqvu

[Access Canberra metadata](https://www.data.act.gov.au/api/views/piuu-cqvu)
provides the attribution, licence, update time and register size. The CLI
checks all field counts against a single bounded Socrata download. A
missing column, inconsistent size or future timestamp fails the query.
Class names can be separated by semicolons. Preserve all classes and
the original condition text for each result.

Invalid queries, or no match in a populated register, exit 2. An
empty register exits 6, even with matching zero counts, because the portal has
answered that way for a populated register. A missing time zone exits 3, blocked or rate
limited 4, network failure 5 and unverifiable register 6. The CLI withholds
conflicting identifiers, unreadable records and active labels outside the
printed period. JSON includes skipped positions in source order. The
fixture substitutes fictional names and numbers in three trimmed entries.

The ACT data portal’s robots.txt asks for one second between requests.
