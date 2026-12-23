# EPB register source notes

- Primary source: https://epbr.building.govt.nz/
- Authentication: none
- Last verified: 2026-12-23

The public search sends one of `address`, `city` or `suburb` to `/results/`. The CLI checks the echoed filter, the default remediation filter, unique building links and the published count. It rejects pagination, truncation and searches with 500 or more rows as a precaution against upstream caps. Completeness refers to this filtered page only.

The building UUID in `/building-views/?id=…` differs from the council reference and the EPB notice ID. The CLI reads the public Building Record fields. Date of Notice is timezone independent. User-local timestamps are converted to Pacific/Auckland before extracting calendar dates. No deadline is calculated.

The trimmed fixtures retain factual fields for a public commercial building and omit photographs, form state and site scripts. No caching. The site gives no refresh interval.

JSON uses the provenance helpers in `scripts/provenance.py`. Retrieval time is UTC. Exit 2 means invalid input, no matches or a search to narrow, 4 means blocked or rate limited, 5 means unavailable and 6 means the page or record could not be verified.
