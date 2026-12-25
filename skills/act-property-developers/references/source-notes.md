# Source notes

- Primary owner: ACT Government
- Primary source: https://www.data.act.gov.au/d/f43m-3jzy
- Data licence: ACT Government. No dataset-specific licence stated.
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [ACT Government metadata](https://www.data.act.gov.au/api/views/f43m-3jzy.json) identifies Access Canberra as the source of licensing records. Check the dataset ID, attribution, rowsUpdatedAt and column counts. After one second, request selected fields plus portal row IDs and times from the [Socrata resource](https://www.data.act.gov.au/resource/f43m-3jzy.json). Neither step uses authentication or a cache. Filters are local.

Flag a snapshot more than 72 hours old. Reject a future timestamp beyond five minutes of clock tolerance, a count over 1,000, incomplete field counts or duplicate licence numbers. These are local safeguards. The portal gives no guaranteed update interval. An Active record with expiry before today in Canberra also triggers a warning. The source supplies status. The skill does not determine it from dates.

On verification the 23 December UTC snapshot contained 33 licences, 13 populated conditions fields and one populated regulatory action field. Trading names, ABNs and ACNs can be absent. Preserve the text of conditions and actions. [ACT Planning](https://www.planning.act.gov.au/professionals/regulation-and-responsibilities/property-developers-licensing-scheme) describes the scope of the register. For [copyright](https://www.act.gov.au/copyright) and privacy, the trimmed fixture uses fictional names, numbers and terms.

The ACT data portal’s robots.txt asks for one second between requests.
