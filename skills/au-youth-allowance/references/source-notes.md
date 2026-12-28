# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/how-much-youth-allowance-for-students-and-apprentices-you-can-get?context=43916
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The [job seeker page](https://www.servicesaustralia.gov.au/how-much-youth-allowance-for-job-seekers-you-can-get?context=43921)
has one table. The student page has a dated general table and an undated
higher rate table under Other rates. Verify the section and qualifying topics
before returning higher rates. Neither page is paginated.
Robots permits these paths with a 10-second crawl delay.

Use the heading date as published. Warn on future rates or a date before 1 January for students and the latest of
1 January, 20 March and 20 September for the job seeker table in Canberra
(Australia/Sydney). These are table dates. Individual rows may change
at different times. Cross-check the visible revision with dateModified.
Reject unexpected labels and duplicate conditions, including any change
to the carer exemptions. Keep independently readable rows.

Fixtures trim the tables and page dates, omitting editor attributes.
The higher rate fixture keeps the qualifying section headings only.
© Commonwealth of Australia, Services Australia. Run scripts/test_contract.py
offline and scripts/smoke_test.py for one live student page check.
Exit 2 means invalid input, 3 missing time zone data, 4 blocked or rate
limited, 5 fetch failure and 6 changed or unverified data.
