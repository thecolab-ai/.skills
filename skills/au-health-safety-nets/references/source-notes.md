# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/what-are-medicare-safety-nets-thresholds?context=22001
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Medicare is a five-column table. PBS publishes three separate lists
on its [thresholds page](https://www.servicesaustralia.gov.au/pbs-safety-net-thresholds?context=22016).
Match each PBS amount to its patient label across all lists. The two
pages are unpaginated and allowed by [robots.txt](https://www.servicesaustralia.gov.au/robots.txt).
Wait at least 10 seconds between requests (Crawl-delay: 10).

Reject hidden or withdrawn sections, table headings, lists and shared conditions.
Skip individual unsafe entries with a partial-result warning. Match
label variants across typography changes and keep monetary values and
percentage prefixes literal. The Medicare notice comes from the payment
and annual threshold paragraphs immediately before the table heading.
The PBS notice includes the calendar-year reset wording above the lists.
Verify visible and structured modification dates against one another.
Read the year from the Medicare heading or PBS introduction. A revision
can precede that year from December. In Canberra (Australia/Sydney),
allow a historical schedule or an upcoming schedule in December
with an explicit warning. Reject other year mismatches.

Fixtures retain relevant sections and revision dates. Run
scripts/test_contract.py offline and scripts/smoke_test.py for fixture
checks plus one live Medicare request. Exit 2 means invalid input, 3
missing time zone data, 4 blocked or limited, 5 network failure and 6
changed, stale or unverifiable data. © Commonwealth of Australia,
Services Australia.
