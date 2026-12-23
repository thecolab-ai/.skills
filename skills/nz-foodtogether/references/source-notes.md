# Source notes

- Primary owner: Foodtogether Aotearoa
- Primary source: https://foodtogether.co.nz/
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: foodtogether.co.nz, foodtogether-site.white-disk-c45b.workers.dev
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public finder loads [hubs](https://foodtogether-site.white-disk-c45b.workers.dev/hubs)
with one GET. Read the site first for the notice, the connection to the
feed and the GST label. No credentials, storage or admin endpoints.
No independent total or paging. Check each declared market has a hub
and each hub has a unique ID. Filter after reading the complete file.

Match the public status display. An invitation overrides a normal
membership label. During a break or pause retain both the break or pause
and any invitation restriction. Never derive an order URL. The feed
timestamp is `latest_data`, with no promised update interval. Fourteen
days is a local threshold. The fixture retains public listing fields only.

Exit 2 means invalid input or no match, 4 blocked or rate limited, 5
network error and 6 changed or incomplete directory data.
