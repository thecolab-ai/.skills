# Source notes

- Primary source: https://www.kingsseeds.co.nz
- Primary owner: Kings Seeds (NZ) Ltd
- Authentication: none
- Last verified: 2026-12-27
- Data licence: No open licence identified

The [terms](https://www.kingsseeds.co.nz/pages/terms-conditions) distinguish retail and wholesale prices. The [robots file](https://www.kingsseeds.co.nz/robots.txt) restricts certain sorting and filtering URLs. Use plain collection paths and feed paging only.

Read /collections.json to the first short page (250 per page, five pages maximum). The public collection count can be lower than the index count. Carrot had 14 products on the storefront versus 16 in the index. Match the count on /collections/HANDLE to distinct products from its /products.json pages of 50. Use smaller category handles for collections above 250 products. Reject incomplete batches and repeated product identities. Report skipped records for ambiguous or malformed packets, including duplicate packet SKUs, 100 or more variants per product or multiple packet SKUs on one product. The badge list uses only product tags prefixed with `badge::`.

The public feed also includes options absent from the retail page. For example Amsterdam Sprint displayed only 1000 seeds. Exclude all non-packet variants. The fixture retains the count element, selected index entries and only the packet fields from the carrot feed. Product timestamps changed with requests. Leave packet update dates unknown. Collection records can be older.

A verified empty listing exits 0. Check the source before relying on availability.
