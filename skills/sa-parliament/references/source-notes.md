# Source notes

- Primary owner: Parliament of South Australia
- Primary source: https://www.parliament.sa.gov.au/en/Legislation/SALT
- Data licence: No open licence identified for SALT
- Declared outbound hosts: www.parliament.sa.gov.au,salt.parliament.sa.gov.au,prod-internet-salt-functionapp.azurewebsites.net
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public tracker at https://salt.parliament.sa.gov.au/ sends a GET to
https://prod-internet-salt-functionapp.azurewebsites.net/api/SearchByKeyword/
with a repeated keywords parameter for each word. It links results to
/bill/<id> and /motion/<id>. The array has no paging or completeness
metadata. An empty source array exits 6, because it has no count or message to confirm it. A local filter that excludes every source row returns code 2. A missing
title value is reported as null with a warning. Malformed records,
duplicate type and ID pairs and future dates make results partial.
An unreadable response or no verified result after skips gives 6.
Blocked requests return 4 and network failures 5.

Use the search status as displayed. The API can supply a null status
and a placeholder introduction date of year 0001. Preserve these as
unknown. Use only the date part of the unzoned dateIntroduced field.
Fixtures retain selected factual index fields, excluding member details.
