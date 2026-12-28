# Source notes

- Primary owner: Audax Australia
- Primary source: https://audax.org.au/ride/event-register/
- Data licence: Copyright Audax Australia. All rights reserved.
- Declared outbound hosts: audax.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one public HTML table without opening the view or registration
dialogs. No cache or documented update interval. Check the default
one-month selection and From Date against Sydney time (AEST or AEDT). Reject future starts and warn if the window starts before yesterday.
Do not infer a ride time zone from this check. Reject unexpected paging or changed columns. Omit organiser details and moon
phases. Include status icon text alongside progress labels.

[Audax policies](https://audax.org.au/home/audax-policies/) include ride
entry terms. The register gives no open data licence. The fixture keeps
trimmed table structure with substitute event names, IDs and organiser
fields.

Audax robots.txt excludes WordPress administration pages but allows this register.
