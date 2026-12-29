# Source notes

- Primary owner: Taronga Conservation Society Australia
- Primary source: https://www.taronga.org.au/sydney-zoo/whats-on/keeper-talks
- Data licence: © Taronga.org.au. No open licence identified.
- Declared outbound hosts: www.taronga.org.au, taronga.org.au (map links only)
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Each zoo embeds one HTML table as a JSON string behind “View the timetable”.
Decode only that string. Read times and map links from the first column and
activity names and restrictions from the second. Sydney also prints notes on
its Seals for the Wild and Free Flight Birds cards. Retain both sources of
times, including any school holiday exception absent from the table.

The optional activity card uses a unique heading equal to or ending
with the timetable name. Sydney's capybara card has a spelling difference
confirmed by its paragraph. Keep the printed heading and daily schedule
separate from the timetable. Skipped entries count towards total.

The reduced fixture keeps the markup with synthetic times and references.
No map, booking site or other follow-up request is needed.
