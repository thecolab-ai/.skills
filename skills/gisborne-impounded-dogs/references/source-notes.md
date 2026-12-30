# Gisborne District Council

- Authentication: none
- Last verified: 2026-12-26
- [Lost and found dogs](https://www.gdc.govt.nz/services/dogs-and-animals/dogs/lost-and-found-dogs) links to the [published register](https://onlineservices.gdc.govt.nz/general-content/service?serviceName=ImpoundedDogsList&viewer=c9f35116-4b38-4d0a-960c-a9d99724ed70).
- [Use conditions](https://www.gdc.govt.nz/terms-and-conditions) restrict reuse as described in SKILL.md.

The two register links point to the same public HTML table. The viewer
identifier is part of the public link. No login, session cookies or JavaScript
are needed. A cloud connection returned HTTP 403 while a New Zealand home
connection returned the table. Stop on rate limits.

No update schedule is stated. Check the nine headers before selecting fields.
Skip every occurrence of a repeated ID, future intake times and malformed
records. A partial register without a verified match or unrecognised paging
fails with exit 6. An intact empty table with all nine headings reports no
published rows and leaves custody unknown.
The fixture keeps reduced table markup and substitutes example values.

The robots.txt request returned a council webpage, so crawl rules are unknown.
