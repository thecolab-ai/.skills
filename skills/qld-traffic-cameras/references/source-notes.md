# Source notes

- Primary owner: QLD Traffic
- Primary source: https://queensland.opendatasoft.com/explore/dataset/live-traffic-cameras-gold-coast/
- Data licence: CC BY 4.0 (directory)
- Declared outbound hosts: queensland.opendatasoft.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read [catalogue metadata](https://queensland.opendatasoft.com/api/explore/v2.1/catalog/datasets/live-traffic-cameras-gold-coast)
then its /exports/json endpoint. Verify the publisher, licence, full
record count and unique IDs. The sample contains four records with
the metadata count adjusted to match. Image links are returned as data.
There are no requests to camera hosts.

Fail closed on directory processing times over 24 hours old, more than
five minutes in the future or over a minute from a row's publication
time. These are client checks. The portal does not promise image freshness.
Exit 2 covers no matches or invalid filters, 4 blocked or rate limited
requests, 5 network failures and 6 stale, malformed or incomplete data.
