# Source notes

- Primary owner: Australian Government Department of Finance
- Primary source: https://api.tenders.gov.au/ocds/findById/CN4297520
- Data licence: CC BY 3.0 AU with exceptions
- Declared outbound hosts: api.tenders.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the [public API](https://github.com/austender/austender-ocds-api) with one base notice ID. The OCDS 1.1 package includes the original notice and any amendment releases. HTTP 400 can occur for a missing ID. The feed gives no sync interval. Old published dates are valid historical records. The latest data timestamp is the final release date, while the package publication date describes the original.

In the verified samples only the last award has an active marker. Every contract can carry that marker, even a past contract. Check the award marker for completeness without inferring present performance. Match supplier and award references within each release. Each numbered amendment references the original release. Unsupported or incomplete combinations fail closed.

The trimmed CN4128968 fixture excludes addresses and contact details. Checked CN4136480 against contractLastModified and CN4297520 against contractPublished. The [AusTender terms](https://www.tenders.gov.au/infolinks/termsofuse) cover contract notices. No Approach to Market documents or account features are used.
