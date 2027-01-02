# Source notes

- Primary owner: OECD
- Primary source: https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CS,/NZL.Q.CCICP.PB._Z.Y._Z._Z.N
- Data licence: OECD terms allow copying and reuse, including commercial use, with credit. Third-party limits may apply.
- Declared outbound hosts: sdmx.oecd.org
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Series, both with `?lastNObservations=N&format=csvfilewithlabels`:

- Quarterly: `https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CS,/NZL.Q.CCICP.PB._Z.Y._Z._Z.N` (Consumer opinion surveys, DF_CS 4.0)
- Monthly: `https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,/NZL.M.CCICP.IX._Z.AA.IX._Z.H` (Composite leading indicators, DF_CLI 4.1)

The version is left blank in the address, so the current one is served. Every row is checked against the expected area,
frequency, measure, unit, adjustment and method. A different series is an error, not an answer.

On 30 December 2026 the newest figures were 91.4 for 2026-Q4 and 97.91557 for 2026-09.

The OECD's description of the survey dataset says that survey results are generally shown as the difference between
favourable and unfavourable answers. It does not name the New Zealand survey. HTTP 404 from this service means that no
series matches the address.
