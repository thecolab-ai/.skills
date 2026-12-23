# Source notes

- Primary owner: Service Tasmania
- Primary source: https://www.service.tas.gov.au/find-a-service-centre
- Declared outbound hosts: www.service.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the single public HTML directory without the map or any account. Compare all centre cards to the printed total before filtering. The page embeds old closure notices, including undated messages. For each centre require both local notice elements and a unique CSS display rule for each. Only return notices marked for display. Centre details may change at any time and the page modification date is not a per-centre timestamp.

Exit 2 indicates invalid arguments or an unknown town, 4 blocked or rate limited, 5 network failure and 6 an unverifiable directory. Inspect `error.message` and any `retry_after` in JSON.

The [copyright notice](https://www.tas.gov.au/codi) restricts reuse to attributed non-commercial use unless separately authorised. The fixture uses synthetic values in trimmed directory markup.
